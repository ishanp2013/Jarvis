package com.jarvis.phone;

import android.content.Context;
import android.graphics.Matrix;
import android.graphics.SurfaceTexture;
import android.media.MediaCodec;
import android.media.MediaFormat;
import android.os.Build;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.Looper;
import android.os.SystemClock;
import android.view.GestureDetector;
import android.view.MotionEvent;
import android.view.ScaleGestureDetector;
import android.view.Surface;
import android.view.TextureView;
import com.google.firebase.database.ChildEventListener;
import com.google.firebase.database.DataSnapshot;
import com.google.firebase.database.DatabaseError;
import com.google.firebase.database.DatabaseReference;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.security.SecureRandom;
import java.util.ArrayDeque;
import java.util.Locale;
import org.json.JSONObject;

/** The laptop's screen, live. It asks the laptop for video only while it's showing; two fingers zoom, a double tap zooms in or out. */
final class ScreenView extends TextureView implements TextureView.SurfaceTextureListener {
    /** What the screen around this view needs to hear about. Always on the main thread. */
    interface Listener {
        void note(String text);        // "" when the picture is showing
    }

    private static final int ASK_EVERY = 3000;             // the laptop stops 12 seconds after the last ask
    private static final int LONGEST = 15 * 60 * 1000;     // then you tap to go on, so a forgotten phone doesn't use up the free data
    private final Handler main = new Handler(Looper.getMainLooper());
    private final Listener listener;
    private DatabaseReference root, place;
    private ChildEventListener pieces;
    private Link link;
    private long offset, began, lastPiece;
    private String session = "";
    private volatile String current = "";
    private int got;
    private Surface surface;
    private HandlerThread thread;
    private Handler work;
    // used on the work thread only
    private MediaCodec codec;
    private final ArrayDeque<byte[]> waiting = new ArrayDeque<>();
    private final ArrayDeque<Integer> free = new ArrayDeque<>();
    private long frame, next;
    // the picture's place on the phone
    private int videoWidth, videoHeight;
    private float zoom = 1, moveX, moveY;
    private boolean paused, restarting, silent;

    ScreenView(Context c, Listener listener) {
        super(c);
        this.listener = listener;
        setSurfaceTextureListener(this);
        ScaleGestureDetector pinch = new ScaleGestureDetector(c, new ScaleGestureDetector.SimpleOnScaleGestureListener() {
            @Override public boolean onScale(ScaleGestureDetector d) {
                zoomAt(d.getScaleFactor(), d.getFocusX(), d.getFocusY());
                return true;
            }
        });
        GestureDetector touch = new GestureDetector(c, new GestureDetector.SimpleOnGestureListener() {
            @Override public boolean onDown(MotionEvent e) { return true; }
            @Override public boolean onScroll(MotionEvent a, MotionEvent b, float dx, float dy) {
                moveX -= dx;
                moveY -= dy;
                place();
                return true;
            }
            @Override public boolean onDoubleTap(MotionEvent e) {
                zoomAt(zoom > 1.2f ? 1 / zoom : 3, e.getX(), e.getY());
                return true;
            }
            @Override public boolean onSingleTapUp(MotionEvent e) {
                if (paused) {
                    paused = false;
                    begin();
                }
                return true;
            }
        });
        setOnTouchListener((v, e) -> {
            pinch.onTouchEvent(e);
            if (!pinch.isInProgress()) touch.onTouchEvent(e);
            return true;
        });
    }

    /** offset: how far this phone's clock is behind the database's. */
    void start(Link link, DatabaseReference root, long offset) {
        this.link = link;
        this.root = root;
        this.offset = offset;
        if (surface != null && session.isEmpty()) begin();
    }

    void clock(long offset) {
        this.offset = offset;
    }

    void stop() {
        main.removeCallbacks(ask);
        if (!session.isEmpty()) ask("");
        leave();
    }

    // ---------- asking the laptop
    private final Runnable ask = new Runnable() {
        @Override public void run() {
            long now = System.currentTimeMillis();
            if (now - began > LONGEST) {
                stop();
                paused = true;
                listener.note("Paused to save data. Tap to go on.");
                return;
            }
            silent = now - lastPiece > 10000;
            if (silent) listener.note("No picture from the laptop. Is it on, and is Jarvis running?");
            ask(session);
            main.postDelayed(this, ASK_EVERY);
        }
    };

    private void ask(String which) {
        if (root == null) return;
        try {
            JSONObject m = new JSONObject().put("view", which).put("got", got).put("ts", System.currentTimeMillis() + offset);
            root.child("up").push().child("m").setValue(link.seal(m));
        } catch (Exception e) {
            listener.note("Couldn't ask the laptop.");
        }
    }

    private void begin() {
        restarting = false;
        if (root == null || surface == null || paused) return;
        main.removeCallbacks(ask);
        leave();
        byte[] id = new byte[8];
        new SecureRandom().nextBytes(id);
        StringBuilder hex = new StringBuilder();
        for (byte b : id) hex.append(String.format(Locale.ROOT, "%02x", b));
        session = current = hex.toString();
        got = 0;
        began = lastPiece = System.currentTimeMillis();
        thread = new HandlerThread("screen");
        thread.start();
        work = new Handler(thread.getLooper());
        listener.note("Asking the laptop for its screen…");
        place = root.child("status/live").child(session);
        pieces = new ChildEventListener() {
            @Override public void onChildAdded(DataSnapshot s, String before) { receive(s.getKey(), s.getValue(String.class)); }
            @Override public void onChildChanged(DataSnapshot s, String before) { }
            @Override public void onChildRemoved(DataSnapshot s) { }
            @Override public void onChildMoved(DataSnapshot s, String before) { }
            @Override public void onCancelled(DatabaseError e) { listener.note("This phone isn't allowed in. Pair it again."); }
        };
        place.addChildEventListener(pieces);
        ask.run();
    }

    private void leave() {
        session = current = "";
        if (place != null) place.removeEventListener(pieces);
        place = null;
        if (thread == null) return;
        HandlerThread old = thread;
        thread = null;
        work.post(() -> {
            letGo();
            old.quit();
        });
        try {
            old.join(1500);                  // the picture's surface may only go away after the player has
        } catch (InterruptedException ignored) {
        }
    }

    // ---------- what arrives: session, number, then V + size + frames, or M + a note
    private void receive(String key, String sealed) {
        if (restarting) return;
        lastPiece = System.currentTimeMillis();
        if (silent) {
            silent = false;
            listener.note("");
        }
        int number;
        try {
            number = Integer.parseInt(key);
        } catch (NumberFormatException e) {
            return;
        }
        if (number != got + 1) {             // a gap (the phone was offline for a while): start again from a full picture
            restarting = true;
            main.removeCallbacks(ask);
            main.postDelayed(() -> { if (restarting && !session.isEmpty()) begin(); }, 300);
            return;
        }
        got = number;
        final String mine = session;
        work.post(() -> {
            if (!mine.equals(current)) return;
            try {
                ByteBuffer b = ByteBuffer.wrap(link.open(sealed, "screen"));
                byte[] id = new byte[16];
                b.get(id);
                if (!mine.equals(new String(id, StandardCharsets.US_ASCII)) || b.getInt() != number) return;
                if (b.get() == 'M') {
                    byte[] text = new byte[b.remaining()];
                    b.get(text);
                    main.post(() -> listener.note(new String(text, StandardCharsets.UTF_8)));
                    return;
                }
                int w = b.getShort() & 0xffff, h = b.getShort() & 0xffff;
                while (b.remaining() > 4) {
                    byte[] one = new byte[b.getInt()];
                    b.get(one);
                    if (codec == null) open(w, h, one, mine);
                    waiting.add(one);
                }
                feed();
            } catch (Exception e) {
                failed(mine);
            }
        });
    }

    private void failed(String mine) {
        main.post(() -> {
            if (!mine.equals(session)) return;
            listener.note("The picture broke up. Trying again…");
            main.removeCallbacks(ask);
            main.postDelayed(() -> { if (mine.equals(session)) begin(); }, 1000);
        });
    }

    // ---------- playing it (work thread)
    private void open(int w, int h, byte[] first, String mine) throws Exception {
        MediaFormat f = MediaFormat.createVideoFormat(MediaFormat.MIMETYPE_VIDEO_AVC, w, h);
        byte[][] head = settings(first);
        if (head[0] != null && head[1] != null) {
            f.setByteBuffer("csd-0", ByteBuffer.wrap(head[0]));
            f.setByteBuffer("csd-1", ByteBuffer.wrap(head[1]));
        }
        if (Build.VERSION.SDK_INT >= 30) f.setInteger(MediaFormat.KEY_LOW_LATENCY, 1);
        f.setInteger(MediaFormat.KEY_PRIORITY, 0);
        codec = MediaCodec.createDecoderByType(MediaFormat.MIMETYPE_VIDEO_AVC);
        codec.setCallback(new MediaCodec.Callback() {
            @Override public void onInputBufferAvailable(MediaCodec c, int index) {
                if (c != codec) return;
                free.add(index);
                feed();
            }
            @Override public void onOutputBufferAvailable(MediaCodec c, int index, MediaCodec.BufferInfo info) {
                if (c != codec) return;
                // several frames arrive together; show them evenly instead of all at once, but never fall far behind
                long now = SystemClock.uptimeMillis();
                next = Math.max(now, Math.min(next + (next - now > 300 ? 25 : 80), now + 500));
                work.postAtTime(() -> { if (c == codec) c.releaseOutputBuffer(index, true); }, next);
            }
            @Override public void onError(MediaCodec c, MediaCodec.CodecException e) { failed(mine); }
            @Override public void onOutputFormatChanged(MediaCodec c, MediaFormat format) { }
        }, work);
        codec.configure(f, surface, null, 0);
        codec.start();
        main.post(() -> {
            videoWidth = w;
            videoHeight = h;
            place();
            listener.note("");
        });
    }

    private void feed() {
        while (codec != null && !waiting.isEmpty() && !free.isEmpty()) {
            byte[] one = waiting.poll();
            int index = free.poll();
            ByteBuffer in = codec.getInputBuffer(index);
            in.clear();
            in.put(one);
            codec.queueInputBuffer(index, 0, one.length, frame++ * 33000, 0);
        }
    }

    private void letGo() {
        waiting.clear();
        free.clear();
        if (codec == null) return;
        try {
            codec.release();
        } catch (Exception ignored) {
        }
        codec = null;
    }

    /** The two pieces of a first frame that describe the video (SPS and PPS), each with its start code. */
    static byte[][] settings(byte[] b) {
        byte[][] out = new byte[2][];
        int start = -1;
        for (int i = 0; i + 3 <= b.length; i++) {
            boolean code = b[i] == 0 && b[i + 1] == 0 && b[i + 2] == 1;
            if (!code && i + 3 < b.length) continue;
            if (start >= 0) {
                int end = code ? (i > 0 && b[i - 1] == 0 ? i - 1 : i) : b.length;
                int type = b[start] & 31;
                if (type == 7 || type == 8) {
                    byte[] part = new byte[end - start + 4];
                    part[3] = 1;
                    System.arraycopy(b, start, part, 4, end - start);
                    out[type - 7] = part;
                }
            }
            if (code) start = i + 3;
        }
        return out;
    }

    // ---------- where the picture sits
    private void zoomAt(float by, float x, float y) {
        float before = zoom;
        zoom = Math.max(1, Math.min(8, zoom * by));
        float real = zoom / before, cx = getWidth() / 2f, cy = getHeight() / 2f;
        moveX = (moveX - (x - cx)) * real + (x - cx);
        moveY = (moveY - (y - cy)) * real + (y - cy);
        place();
    }

    private void place() {
        if (videoWidth == 0 || getWidth() == 0) return;
        float w = getWidth(), h = getHeight(), fit = Math.min(w / videoWidth, h / videoHeight);
        float sw = videoWidth * fit * zoom, sh = videoHeight * fit * zoom;
        float mx = Math.max(0, (sw - w) / 2), my = Math.max(0, (sh - h) / 2);
        moveX = Math.max(-mx, Math.min(mx, moveX));
        moveY = Math.max(-my, Math.min(my, moveY));
        Matrix m = new Matrix();
        m.setScale(sw / w, sh / h, w / 2, h / 2);        // the view stretches the video over itself first
        m.postTranslate(moveX, moveY);
        setTransform(m);
        invalidate();
    }

    @Override public void onSurfaceTextureAvailable(SurfaceTexture t, int w, int h) {
        surface = new Surface(t);
        place();
        begin();
    }

    @Override public void onSurfaceTextureSizeChanged(SurfaceTexture t, int w, int h) { place(); }

    @Override public boolean onSurfaceTextureDestroyed(SurfaceTexture t) {
        stop();
        if (surface != null) surface.release();
        surface = null;
        return true;
    }

    @Override public void onSurfaceTextureUpdated(SurfaceTexture t) { }
}
