package com.jarvis.phone;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Color;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.speech.tts.TextToSpeech;
import android.view.Gravity;
import android.view.View;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.util.Locale;

/** The incoming-call screen. */
public class CallActivity extends Activity {
    private final Handler handler = new Handler(Looper.getMainLooper());
    private final Runnable missed = this::finish;
    private TextToSpeech voice;
    private TextView status;
    private Button answer, decline;
    private boolean answered;

    @Override
    protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        setShowWhenLocked(true);
        setTurnScreenOn(true);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);

        LinearLayout page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        page.setGravity(Gravity.CENTER);
        page.setBackgroundColor(Color.rgb(9, 6, 3));
        page.setPadding(60, 60, 60, 60);
        page.addView(label("J.A.R.V.I.S", 36, Color.rgb(255, 184, 79)));
        status = label("is calling you", 18, Color.WHITE);
        page.addView(status);
        answer = button("Answer", Color.rgb(47, 160, 90));
        decline = button("Decline", Color.rgb(200, 60, 60));
        answer.setOnClickListener(v -> answer(getIntent()));
        decline.setOnClickListener(v -> finish());
        page.addView(answer);
        page.addView(decline);
        setContentView(page);
        handle(getIntent());
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        handle(intent);
    }

    private void handle(Intent intent) {
        if ("decline".equals(intent.getAction())) {
            finish();
        } else if ("answer".equals(intent.getAction())) {
            answer(intent);
        } else if (!answered) {
            handler.removeCallbacks(missed);
            handler.postDelayed(missed, Calls.RING_MS);
        }
    }

    private void answer(Intent intent) {
        if (answered) return;
        answered = true;
        handler.removeCallbacks(missed);
        Calls.stop(this);
        String text = intent.getStringExtra("text");
        status.setText(text);
        answer.setVisibility(View.GONE);
        decline.setText("End call");
        voice = new TextToSpeech(this, result -> {
            if (result == TextToSpeech.SUCCESS && voice != null) {
                voice.setLanguage(Locale.UK);
                voice.speak(text, TextToSpeech.QUEUE_FLUSH, null, "hello");
            }
        });
    }

    private TextView label(String text, int size, int colour) {
        TextView t = new TextView(this);
        t.setText(text);
        t.setTextSize(size);
        t.setTextColor(colour);
        t.setGravity(Gravity.CENTER);
        t.setPadding(0, 20, 0, 20);
        return t;
    }

    private Button button(String text, int colour) {
        Button b = new Button(this);
        b.setText(text);
        b.setTextSize(20);
        b.setBackgroundColor(colour);
        b.setTextColor(Color.WHITE);
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 180);
        p.topMargin = 50;
        b.setLayoutParams(p);
        return b;
    }

    @Override
    protected void onDestroy() {
        handler.removeCallbacks(missed);
        Calls.stop(this);
        if (voice != null) voice.shutdown();
        voice = null;
        super.onDestroy();
    }
}
