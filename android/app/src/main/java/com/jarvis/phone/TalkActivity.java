package com.jarvis.phone;

import android.Manifest;
import android.app.Activity;
import android.app.KeyguardManager;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.media.MediaPlayer;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.speech.RecognitionListener;
import android.speech.RecognizerIntent;
import android.speech.SpeechRecognizer;
import android.speech.tts.TextToSpeech;
import android.speech.tts.UtteranceProgressListener;
import android.util.Base64;
import android.view.Gravity;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import com.google.firebase.database.ChildEventListener;
import com.google.firebase.database.DataSnapshot;
import com.google.firebase.database.DatabaseError;
import com.google.firebase.database.DatabaseReference;
import com.google.firebase.database.FirebaseDatabase;
import com.google.firebase.database.ServerValue;
import com.google.firebase.database.ValueEventListener;
import java.io.File;
import java.io.FileOutputStream;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.Locale;
import org.json.JSONException;
import org.json.JSONObject;

/** A call with Jarvis: you talk, he answers, then he listens again. When he was the one who called, he speaks first. */
public class TalkActivity extends Activity {
    private final Handler handler = new Handler(Looper.getMainLooper());
    private final ArrayDeque<JSONObject> toPlay = new ArrayDeque<>();
    private Link link;
    private DatabaseReference root;
    private ChildEventListener replies;
    private ValueEventListener seenListener, offsetListener;
    private SpeechRecognizer ears;
    private TextToSpeech phoneVoice;
    private MediaPlayer player;
    private TextView status, log, heard;
    private ScrollView scroll;
    private Button talk, look;
    private LinearLayout page;
    private ScreenView screen;               // the laptop's screen, while it's open in this call
    private long offset, seen;
    private boolean signedOut;               // signing in failed: Talk tries again
    private boolean listening, waiting, playing, unlocking, visible;
    private final HashSet<String> handled = new HashSet<>();      // answers already taken in, by their id
    private boolean fresh;                   // the listener was just opened again, so what it brings now had been missed
    private int missed;
    private String about;                    // why he called, until you've said something back
    /** Ask for the answers again every few seconds: after a dip in the internet the open line can stay silent without saying so. */
    private final Runnable check = new Runnable() {
        @Override public void run() {
            if (root == null || replies == null) return;
            fresh = true;
            root.child("down").removeEventListener(replies);
            root.child("down").addChildEventListener(replies);
            handler.postDelayed(() -> fresh = false, 1500);
            handler.postDelayed(this, waiting ? 5000 : 15000);
        }
    };
    private final Runnable noAnswer = () -> {
        waiting = false;
        status.setText("No answer yet. Tap Talk to try again.");
    };

    @Override
    protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        String opening = getIntent().getStringExtra("opening");
        if (opening != null) setShowWhenLocked(true);        // an answered call: his words may be heard on a locked phone
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        page.setBackgroundColor(Color.rgb(9, 6, 3));
        page.setPadding(48, 80, 48, 48);
        status = text(18, Color.rgb(255, 184, 79));
        status.setGravity(Gravity.CENTER);
        page.addView(status);
        log = text(17, Color.WHITE);
        scroll = new ScrollView(this);
        scroll.addView(log);
        page.addView(scroll, new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 0, 1));
        heard = text(16, Color.GRAY);
        page.addView(heard);
        talk = new Button(this);
        talk.setText("Talk");
        talk.setTextSize(22);
        talk.setOnClickListener(v -> listen());
        page.addView(talk, new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 200));
        look = new Button(this);
        look.setText("See the screen");
        look.setOnClickListener(v -> showScreen(screen == null));
        page.addView(look);
        Button end = new Button(this);
        end.setText("End call");
        end.setOnClickListener(v -> finish());
        page.addView(end);
        setContentView(page);

        link = Link.load(this);
        if (link == null && opening == null) {
            status.setText("Not paired yet. Plug into the laptop and pair first.");
            talk.setEnabled(false);
            look.setEnabled(false);
            return;
        }
        if (opening != null) {
            about = opening;
            add("Jarvis: " + opening);
            try {
                toPlay.add(new JSONObject().put("type", "reply").put("text", opening));
            } catch (JSONException ignored) {
            }
            playing = true;                  // he goes first: nothing else plays or listens until he has finished
        }
        phoneVoice = new TextToSpeech(this, r -> handler.post(() -> {
            if (opening != null && phoneVoice != null) playNext();
        }));
        phoneVoice.setOnUtteranceProgressListener(new UtteranceProgressListener() {
            @Override public void onStart(String id) { }
            @Override public void onDone(String id) { handler.post(TalkActivity.this::played); }
            @Override public void onError(String id) { handler.post(TalkActivity.this::played); }
        });
        if (link == null) {
            talk.setEnabled(false);
            look.setEnabled(false);
            return;
        }
        status.setText("Connecting…");
        signIn();
        if (locked()) unlock(null);
    }

    private void signIn() {
        Link.signIn(this, () -> { if (!isDestroyed()) connect(); }, () -> {
            if (isDestroyed()) return;
            signedOut = true;
            status.setText("Couldn't sign in. Check the internet, then tap Talk to try again.");
        });
    }

    // ---------- on a locked phone he can be heard, but only you can talk to him or see the laptop
    private boolean locked() {
        return getSystemService(KeyguardManager.class).isKeyguardLocked();
    }

    private void unlock(Runnable then) {
        if (unlocking) return;
        unlocking = true;
        if (!playing) status.setText("Unlock your phone to talk back.");
        getSystemService(KeyguardManager.class).requestDismissKeyguard(this, new KeyguardManager.KeyguardDismissCallback() {
            @Override public void onDismissSucceeded() {
                handler.postDelayed(() -> {             // give this page a moment to come back to the front
                    unlocking = false;
                    if (!visible) finish();             // you went somewhere else: never listen from the background
                    else if (then != null) then.run();
                    else if (!playing && !waiting) listen();
                }, 400);
            }
            @Override public void onDismissCancelled() { stayed(); }
            @Override public void onDismissError() { stayed(); }
        });
    }

    private void stayed() {
        unlocking = false;
        if (!visible) finish();
        else if (!playing) status.setText("Unlock your phone, then tap Talk to answer back.");
    }

    private void connect() {
        root = FirebaseDatabase.getInstance(link.db).getReference();
        offsetListener = value(s -> {
            offset = s.getValue(Long.class) == null ? 0 : s.getValue(Long.class);
            if (screen != null) screen.clock(offset);
        });
        root.getDatabase().getReference(".info/serverTimeOffset").addValueEventListener(offsetListener);
        seenListener = value(s -> {
            boolean first = seen == 0;
            seen = s.getValue(Long.class) == null ? 0 : s.getValue(Long.class);
            if (first && playing) return;
            if (first && online()) listen();
            else if (first) status.setText("Jarvis is offline. Is the laptop on?");
        });
        root.child("status/seen").addValueEventListener(seenListener);
        replies = new ChildEventListener() {
            @Override public void onChildAdded(DataSnapshot s, String before) { receive(s); }
            @Override public void onChildChanged(DataSnapshot s, String before) { }
            @Override public void onChildRemoved(DataSnapshot s) { }
            @Override public void onChildMoved(DataSnapshot s, String before) { }
            @Override public void onCancelled(DatabaseError e) { status.setText("This phone isn't allowed in. Pair it again."); }
        };
        // anything left over from an earlier call is thrown away before listening for answers
        root.child("down").removeValue((e, r) -> {
            if (isDestroyed()) return;
            root.child("down").addChildEventListener(replies);
            handler.postDelayed(check, 15000);
        });
    }

    /** Opens or closes the laptop's screen above what's being said. The call goes on as normal. */
    private void showScreen(boolean on) {
        if (root == null || on == (screen != null)) return;
        if (on && locked()) {
            unlock(() -> showScreen(true));
            return;
        }
        look.setText(on ? "Hide the screen" : "See the screen");
        if (!on) {
            page.removeView(screen);         // taking it off the page stops the video
            screen = null;
            getWindow().clearFlags(WindowManager.LayoutParams.FLAG_SECURE);
            return;
        }
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        screen = new ScreenView(this, note -> { if (!note.isEmpty()) heard.setText(note); else heard.setText(""); });
        page.addView(screen, 1, new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 0, 2));
        screen.start(link, root, offset);
    }

    private interface Got {
        void value(DataSnapshot s);
    }

    private ValueEventListener value(Got got) {
        return new ValueEventListener() {
            @Override public void onDataChange(DataSnapshot s) { got.value(s); }
            @Override public void onCancelled(DatabaseError e) { status.setText("This phone isn't allowed in. Pair it again."); }
        };
    }

    private boolean online() {
        return seen > 0 && System.currentTimeMillis() + offset - seen < 90000;
    }

    private void listen() {
        if (signedOut) {
            signedOut = false;
            status.setText("Connecting…");
            signIn();
            return;
        }
        if (root == null || listening) return;
        if (locked()) {
            unlock(null);
            return;
        }
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, 1);
            return;
        }
        if (!online()) {
            status.setText("Jarvis is offline. Is the laptop on?");
            return;
        }
        stopPlaying();
        if (ears == null) {
            ears = SpeechRecognizer.createSpeechRecognizer(this);
            ears.setRecognitionListener(new Ears());
        }
        listening = true;
        status.setText("Listening…");
        heard.setText("");
        ears.startListening(new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
                .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                .putExtra(RecognizerIntent.EXTRA_LANGUAGE, "en-GB")
                .putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true));
    }

    @Override
    public void onRequestPermissionsResult(int code, String[] names, int[] results) {
        if (results.length > 0 && results[0] == PackageManager.PERMISSION_GRANTED) listen();
        else status.setText("Jarvis needs the microphone to hear you.");
    }

    private void send(String text) {
        try {
            JSONObject m = new JSONObject().put("text", text).put("ts", System.currentTimeMillis() + offset);
            if (missed > 0) m.put("missed", missed);         // for the laptop's log
            missed = 0;
            if (about != null) m.put("about", about);
            about = null;
            root.child("up").push().child("m").setValue(link.seal(m));
            add("You: " + text);
            status.setText("Sending…");
            waiting = true;
            handler.removeCallbacks(check);
            handler.postDelayed(check, 5000);
            handler.removeCallbacks(noAnswer);
            handler.postDelayed(noAnswer, 120000);
        } catch (Exception e) {
            status.setText("Couldn't send that.");
        }
    }

    private void receive(DataSnapshot s) {
        String sealed = s.child("m").getValue(String.class);
        s.getRef().removeValue();
        if (sealed == null || !handled.add(s.getKey())) return;
        if (fresh) missed++;
        try {
            JSONObject m = link.unseal(sealed);
            boolean show = "screen".equals(m.getString("type"));
            if (show) showScreen(true);
            if (show || "reply".equals(m.getString("type"))) {
                waiting = false;
                handler.removeCallbacks(noAnswer);
                add("Jarvis: " + m.getString("text"));
            } else {
                status.setText(m.getString("text"));
            }
            toPlay.add(m);
            if (!playing) playNext();
        } catch (Exception e) {
            status.setText("Got a message I couldn't read. Pair again.");
        }
    }

    private void playNext() {
        JSONObject m = toPlay.poll();
        if (m == null) return;
        if (listening) {
            ears.cancel();
            listening = false;
        }
        playing = true;
        status.setText(!"wait".equals(m.optString("type")) ? "Jarvis is speaking…" : m.optString("text"));
        String audio = m.optString("audio");
        try {
            if (audio.isEmpty()) throw new IllegalStateException("no audio");
            File file = new File(getCacheDir(), "reply.mp3");
            try (FileOutputStream out = new FileOutputStream(file)) {
                out.write(Base64.decode(audio, Base64.DEFAULT));
            }
            player = new MediaPlayer();
            player.setDataSource(file.getPath());
            player.setOnCompletionListener(p -> played());
            player.prepare();
            player.start();
        } catch (Exception e) {
            phoneVoice.setLanguage(Locale.UK);
            // no voice on this phone: his words are on the screen, so carry on after a moment
            if (phoneVoice.speak(m.optString("text"), TextToSpeech.QUEUE_FLUSH, null, "say") != TextToSpeech.SUCCESS)
                handler.postDelayed(this::played, 3000);
        }
    }

    private void played() {
        if (!playing) return;
        playing = false;
        if (player != null) player.release();
        player = null;
        if (!toPlay.isEmpty()) playNext();
        else if (waiting) status.setText("Jarvis is thinking…");
        else listen();                       // like a phone call: your turn again
    }

    private void stopPlaying() {
        playing = false;
        toPlay.clear();
        if (player != null) player.release();
        player = null;
        if (phoneVoice != null) phoneVoice.stop();
    }

    private class Ears implements RecognitionListener {
        @Override public void onResults(Bundle b) {
            listening = false;
            ArrayList<String> words = b.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
            heard.setText("");
            if (words != null && !words.isEmpty()) send(words.get(0));
        }
        @Override public void onPartialResults(Bundle b) {
            ArrayList<String> words = b.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
            if (words != null && !words.isEmpty()) heard.setText(words.get(0));
        }
        @Override public void onError(int error) {
            listening = false;
            status.setText(error == SpeechRecognizer.ERROR_NO_MATCH || error == SpeechRecognizer.ERROR_SPEECH_TIMEOUT
                    ? "Tap Talk when you're ready." : "Couldn't listen (error " + error + "). Tap Talk to try again.");
        }
        @Override public void onReadyForSpeech(Bundle b) { }
        @Override public void onBeginningOfSpeech() { }
        @Override public void onRmsChanged(float v) { }
        @Override public void onBufferReceived(byte[] bytes) { }
        @Override public void onEndOfSpeech() { status.setText("Sending…"); }
        @Override public void onEvent(int type, Bundle b) { }
    }

    private TextView text(int size, int colour) {
        TextView t = new TextView(this);
        t.setTextSize(size);
        t.setTextColor(colour);
        t.setPadding(0, 16, 0, 16);
        return t;
    }

    private void add(String line) {
        log.append(line + "\n\n");
        scroll.post(() -> scroll.fullScroll(ScrollView.FOCUS_DOWN));
    }

    @Override
    protected void onStart() {
        super.onStart();
        visible = true;
    }

    @Override
    protected void onStop() {
        super.onStop();
        visible = false;
        if (unlocking) return;               // the fingerprint screen is in front for a moment
        if (screen != null) screen.stop();
        finish();                            // leaving the screen ends the call: the microphone never stays on
    }

    @Override
    protected void onDestroy() {
        handler.removeCallbacksAndMessages(null);
        if (root != null && replies != null) {
            root.child("down").removeEventListener(replies);
            root.child("status/seen").removeEventListener(seenListener);
            root.getDatabase().getReference(".info/serverTimeOffset").removeEventListener(offsetListener);
        }
        if (ears != null) ears.destroy();
        stopPlaying();
        if (phoneVoice != null) phoneVoice.shutdown();
        super.onDestroy();
    }
}
