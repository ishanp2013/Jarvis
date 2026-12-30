package com.jarvis.phone;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.view.Gravity;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;
import com.google.firebase.messaging.FirebaseMessaging;

public class MainActivity extends Activity {
    private TextView status;
    private Boolean signedIn, canRing;       // null: not known yet

    @Override
    protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        if (Build.VERSION.SDK_INT >= 33) requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, 1);
        LinearLayout page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        page.setGravity(Gravity.CENTER);
        page.setPadding(60, 60, 60, 60);
        status = new TextView(this);
        status.setTextSize(20);
        status.setGravity(Gravity.CENTER);
        page.addView(status);

        Button call = new Button(this);
        call.setText("Call Jarvis");
        call.setTextSize(24);
        call.setOnClickListener(v -> startActivity(new Intent(this, TalkActivity.class)));
        page.addView(call, new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 220));
        Button screen = new Button(this);
        screen.setText("See my laptop's screen");
        screen.setTextSize(20);
        screen.setOnClickListener(v -> startActivity(new Intent(this, ScreenActivity.class)));
        page.addView(screen, new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 200));
        Link.signIn(this, () -> { signedIn = true; show(); }, () -> { signedIn = false; show(); });
        Link.load(this);

        Button test = new Button(this);
        test.setText("Test ring in 5 seconds");
        test.setOnClickListener(v -> new Handler(Looper.getMainLooper()).postDelayed(
                () -> Calls.ring(getApplicationContext(), "Hello, this is Jarvis."), 5000));
        page.addView(test);

        Button settings = new Button(this);
        settings.setText("App settings");
        settings.setOnClickListener(v -> startActivity(new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                Uri.parse("package:" + getPackageName()))));
        page.addView(settings);
        setContentView(page);

        FirebaseMessaging.getInstance().getToken().addOnCompleteListener(task -> {
            canRing = task.isSuccessful();
            if (canRing) Calls.saveToken(this, task.getResult());
            show();
        });
    }

    /** "Ready" only when everything a call needs really works. */
    private void show() {
        boolean silent = Build.VERSION.SDK_INT >= 33
                && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED;
        if (Boolean.FALSE.equals(signedIn)) status.setText("Couldn't sign in. Check the internet, then open the app again.");
        else if (Boolean.FALSE.equals(canRing)) status.setText("Couldn't connect. Check the internet and Google Play services.");
        else if (signedIn == null || canRing == null) status.setText("Connecting…");
        else if (silent) status.setText("Jarvis can't ring this phone yet: allow notifications in App settings.");
        else status.setText("Ready. Jarvis can ring this phone.");
    }

    @Override
    protected void onResume() {
        super.onResume();
        show();                              // you may have just allowed notifications
    }
}
