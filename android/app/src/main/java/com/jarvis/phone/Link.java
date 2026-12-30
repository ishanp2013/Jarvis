package com.jarvis.phone;

import android.content.Context;
import android.content.SharedPreferences;
import android.util.Base64;
import com.google.firebase.auth.FirebaseAuth;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.security.SecureRandom;
import javax.crypto.Cipher;
import javax.crypto.spec.GCMParameterSpec;
import javax.crypto.spec.SecretKeySpec;
import org.json.JSONObject;

/** The pairing with the laptop: the database address and the key that scrambles everything sent through it. */
final class Link {
    final String db;
    private final SecretKeySpec key;

    private Link(String db, byte[] key) {
        this.db = db;
        this.key = new SecretKeySpec(key, "AES");
    }

    /** The saved pairing, or null. A new pair.json copied over the cable is taken in first, then deleted. */
    static Link load(Context c) {
        SharedPreferences saved = c.getSharedPreferences("link", Context.MODE_PRIVATE);
        File dropped = new File(c.getExternalFilesDir(null), "pair.json");
        if (dropped.exists()) {
            try {
                JSONObject j = new JSONObject(new String(Files.readAllBytes(dropped.toPath()), StandardCharsets.UTF_8));
                saved.edit().putString("db", j.getString("db")).putString("key", j.getString("key")).apply();
                dropped.delete();
            } catch (Exception ignored) {
                // half copied: try again next time
            }
        }
        String db = saved.getString("db", null), key = saved.getString("key", null);
        return db == null || key == null ? null : new Link(db, Base64.decode(key, Base64.DEFAULT));
    }

    /** Signs this phone in without a name or password, and notes its id for the laptop to read over the cable. */
    static void signIn(Context c, Runnable then, Runnable failed) {
        FirebaseAuth auth = FirebaseAuth.getInstance();
        if (auth.getCurrentUser() != null) {
            save(c, auth.getCurrentUser().getUid());
            if (then != null) then.run();
            return;
        }
        auth.signInAnonymously().addOnSuccessListener(r -> {
            save(c, r.getUser().getUid());
            if (then != null) then.run();
        }).addOnFailureListener(e -> failed.run());
    }

    private static void save(Context c, String uid) {
        try (FileOutputStream out = new FileOutputStream(new File(c.getExternalFilesDir(null), "uid.txt"))) {
            out.write(uid.getBytes(StandardCharsets.UTF_8));
        } catch (IOException ignored) {
        }
    }

    String seal(JSONObject message) throws Exception {
        byte[] iv = new byte[12];
        new SecureRandom().nextBytes(iv);
        Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
        c.init(Cipher.ENCRYPT_MODE, key, new GCMParameterSpec(128, iv));
        c.updateAAD("up".getBytes(StandardCharsets.UTF_8));
        byte[] body = c.doFinal(message.toString().getBytes(StandardCharsets.UTF_8));
        byte[] all = new byte[iv.length + body.length];
        System.arraycopy(iv, 0, all, 0, iv.length);
        System.arraycopy(body, 0, all, iv.length, body.length);
        return Base64.encodeToString(all, Base64.NO_WRAP);
    }

    JSONObject unseal(String text) throws Exception {
        return new JSONObject(new String(open(text, "down"), StandardCharsets.UTF_8));
    }

    /** Unscrambles something from the laptop. `what` must be what the laptop sealed it as. */
    byte[] open(String text, String what) throws Exception {
        byte[] all = Base64.decode(text, Base64.DEFAULT);
        Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
        c.init(Cipher.DECRYPT_MODE, key, new GCMParameterSpec(128, all, 0, 12));
        c.updateAAD(what.getBytes(StandardCharsets.UTF_8));
        return c.doFinal(all, 12, all.length - 12);
    }
}
