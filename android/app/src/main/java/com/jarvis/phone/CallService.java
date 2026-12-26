package com.jarvis.phone;

import com.google.firebase.messaging.FirebaseMessagingService;
import com.google.firebase.messaging.RemoteMessage;

public class CallService extends FirebaseMessagingService {
    @Override
    public void onMessageReceived(RemoteMessage message) {
        if ("call".equals(message.getData().get("type"))) {
            String text = message.getData().get("text");
            Calls.ring(this, text == null ? "Hello, this is Jarvis." : text);
        }
    }

    @Override
    public void onNewToken(String token) {
        Calls.saveToken(this, token);
    }
}
