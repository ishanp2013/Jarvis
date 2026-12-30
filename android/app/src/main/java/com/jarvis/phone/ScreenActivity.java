package com.jarvis.phone;

import android.app.Activity;
import android.graphics.Color;
import android.os.Bundle;
import android.view.Gravity;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.view.WindowManager;
import android.widget.FrameLayout;
import android.widget.TextView;
import com.google.firebase.database.DataSnapshot;
import com.google.firebase.database.DatabaseError;
import com.google.firebase.database.DatabaseReference;
import com.google.firebase.database.FirebaseDatabase;
import com.google.firebase.database.ValueEventListener;

/** The laptop's screen over the whole phone. Leaving it stops the video. */
public class ScreenActivity extends Activity {
    private ScreenView screen;
    private DatabaseReference clock;
    private ValueEventListener clockListener;

    @Override
    protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        // keep the phone awake, and keep the laptop's screen out of this phone's screenshots and recent-apps pictures
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON | WindowManager.LayoutParams.FLAG_SECURE);
        FrameLayout page = new FrameLayout(this);
        page.setBackgroundColor(Color.BLACK);
        TextView note = new TextView(this);
        note.setTextColor(Color.rgb(255, 184, 79));
        note.setTextSize(18);
        note.setGravity(Gravity.CENTER);
        note.setPadding(60, 20, 60, 20);
        screen = new ScreenView(this, note::setText);
        page.addView(screen);
        page.addView(note, new FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.WRAP_CONTENT, Gravity.CENTER));
        setContentView(page);
        if (android.os.Build.VERSION.SDK_INT >= 30) {
            WindowInsetsController bars = getWindow().getInsetsController();
            if (bars != null) {
                bars.hide(WindowInsets.Type.systemBars());
                bars.setSystemBarsBehavior(WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
            }
        }

        Link link = Link.load(this);
        if (link == null) {
            note.setText("Not paired yet. Plug into the laptop and pair first.");
            return;
        }
        note.setText("Connecting…");
        Link.signIn(this, () -> {
            if (isFinishing()) return;
            DatabaseReference root = FirebaseDatabase.getInstance(link.db).getReference();
            clock = root.getDatabase().getReference(".info/serverTimeOffset");
            clockListener = new ValueEventListener() {
                @Override public void onDataChange(DataSnapshot s) {
                    Long ms = s.getValue(Long.class);
                    screen.start(link, root, ms == null ? 0 : ms);
                }
                @Override public void onCancelled(DatabaseError e) { }
            };
            clock.addValueEventListener(clockListener);
        }, () -> note.setText("Couldn't sign in. Check the internet, go back and try again."));
    }

    @Override
    protected void onStop() {
        super.onStop();
        screen.stop();
        if (clock != null) clock.removeEventListener(clockListener);
        finish();
    }
}
