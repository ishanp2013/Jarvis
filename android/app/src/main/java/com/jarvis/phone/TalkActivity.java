package com.jarvis.phone;

import android.Manifest;
import android.app.Activity;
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
import java.util.Locale;
import org.json.JSONObject;

/** A call to Jarvis: you talk, he answers, then he listens again. */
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
    private Button talk;
    private long offset, seen;
    private boolean listening, waiting, playing;
    private final Runnable noAnswer = () -> {
        waiting = false;
        status.setText("No answer yet. Tap Talk to try again.");
    };

    @Override
    protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        LinearLayout page = new LinearLayout(this);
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
        Button end = new Button(this);
        end.setText("End call");
        end.setOnClickListener(v -> finish());
        page.addView(end);
        setContentView(page);

        link = Link.load(this);
        if (link == null) {
            status.setText("Not paired yet. Plug into the laptop and pair first.");
            talk.setEnabled(false);
            return;
        }
        phoneVoice = new TextToSpeech(this, r -> { });
        phoneVoice.setOnUtteranceProgressListener(new UtteranceProgressListener() {
            @Override public void onStart(String id) { }
            @Override public void onDone(String id) { handler.post(TalkActivity.this::played); }
            @Override public void onError(String id) { handler.post(TalkActivity.this::played); }
        });
        status.setText("Connecting…");
        Link.signIn(this, this::connect);
    }

    private void connect() {
        root = FirebaseDatabase.getInstance(link.db).getReference();
        offsetListener = value(s -> offset = s.getValue(Long.class) == null ? 0 : s.getValue(Long.class));
        root.getDatabase().getReference(".info/serverTimeOffset").addValueEventListener(offsetListener);
        seenListener = value(s -> {
            boolean first = seen == 0;
            seen = s.getValue(Long.class) == null ? 0 : s.getValue(Long.class);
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
        root.child("down").removeValue((e, r) -> root.child("down").addChildEventListener(replies));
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
        if (root == null || listening) return;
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
            root.child("up").push().child("m").setValue(link.seal(m));
            add("You: " + text);
            status.setText("Sending…");
            waiting = true;
            handler.removeCallbacks(noAnswer);
            handler.postDelayed(noAnswer, 120000);
        } catch (Exception e) {
            status.setText("Couldn't send that.");
        }
    }

    private void receive(DataSnapshot s) {
        String sealed = s.child("m").getValue(String.class);
        s.getRef().removeValue();
        if (sealed == null) return;
        try {
            JSONObject m = link.unseal(sealed);
            if ("reply".equals(m.getString("type"))) {
                waiting = false;
                handler.removeCallbacks(noAnswer);
                add("Jarvis: " + m.getString("text"));
            } else {
                status.setText("Jarvis is thinking…");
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
        status.setText("reply".equals(m.optString("type")) ? "Jarvis is speaking…" : "Jarvis is thinking…");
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
            phoneVoice.speak(m.optString("text"), TextToSpeech.QUEUE_FLUSH, null, "say");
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
    protected void onStop() {
        super.onStop();
        finish();                            // leaving the screen ends the call: the microphone never stays on
    }

    @Override
    protected void onDestroy() {
        handler.removeCallbacks(noAnswer);
        if (root != null && replies != null) {
            root.child("down").removeEventListener(replies);
            root.child("status/seen").removeEventListener(seenListener);
        }
        if (ears != null) ears.destroy();
        stopPlaying();
        if (phoneVoice != null) phoneVoice.shutdown();
        super.onDestroy();
    }
}
