package com.jarvis.phone;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.media.AudioAttributes;
import android.media.RingtoneManager;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;

/** The ringing notification, and the address the laptop needs to reach this phone. */
final class Calls {
    static final String CHANNEL = "calls";
    static final int ID = 1;
    static final long RING_MS = 45000;

    static void ring(Context c, String text) {
        NotificationManager nm = c.getSystemService(NotificationManager.class);
        NotificationChannel ch = new NotificationChannel(CHANNEL, "Calls from Jarvis", NotificationManager.IMPORTANCE_HIGH);
        ch.setSound(RingtoneManager.getDefaultUri(RingtoneManager.TYPE_RINGTONE),
                new AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_NOTIFICATION_RINGTONE).build());
        ch.enableVibration(true);
        ch.setVibrationPattern(new long[]{0, 1000, 800, 1000, 800});
        ch.setLockscreenVisibility(Notification.VISIBILITY_PUBLIC);
        nm.createNotificationChannel(ch);

        Notification n = new Notification.Builder(c, CHANNEL)
                .setSmallIcon(android.R.drawable.sym_call_incoming)
                .setContentTitle("Jarvis is calling")
                .setContentText("Tap to answer")
                .setCategory(Notification.CATEGORY_CALL)
                .setVisibility(Notification.VISIBILITY_PUBLIC)
                .setOngoing(true)
                .setTimeoutAfter(RING_MS)
                .setContentIntent(open(c, "ringing", text, 0))
                .setFullScreenIntent(open(c, "ringing", text, 0), true)
                .addAction(new Notification.Action.Builder(null, "Decline", open(c, "decline", text, 1)).build())
                .addAction(new Notification.Action.Builder(null, "Answer", open(c, "answer", text, 2)).build())
                .build();
        n.flags |= Notification.FLAG_INSISTENT;      // keep ringing until answered, declined or timed out
        nm.notify(ID, n);
    }

    private static PendingIntent open(Context c, String what, String text, int code) {
        Intent i = new Intent(c, CallActivity.class).setAction(what).putExtra("text", text)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        return PendingIntent.getActivity(c, code, i, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }

    static void stop(Context c) {
        c.getSystemService(NotificationManager.class).cancel(ID);
    }

    /** Written to this app's own folder, where the laptop reads it once over the USB cable. */
    static void saveToken(Context c, String token) {
        try (FileOutputStream out = new FileOutputStream(new File(c.getExternalFilesDir(null), "token.txt"))) {
            out.write(token.getBytes(StandardCharsets.UTF_8));
        } catch (IOException ignored) {
        }
    }
}
