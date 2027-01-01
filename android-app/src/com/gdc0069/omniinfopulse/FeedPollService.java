package com.gdc0069.omniinfopulse;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Build;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.HashSet;
import java.util.Set;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public class FeedPollService extends Service {
    public static final String ACTION_FEED_UPDATED = "com.gdc0069.omniinfopulse.FEED_UPDATED";
    private static final String CH_BREAKING = "omni_breaking_alerts";
    private static final String CH_STATUS = "omni_bg_status";
    private static final String KEY_SEEN_IDS = "seen_breaking_ids";
    private static final String KEY_LAST_GEN = "last_generated_at";

    private final Handler handler = new Handler(Looper.getMainLooper());
    private final ExecutorService executor = Executors.newSingleThreadExecutor();
    private boolean running = false;

    private final Runnable pollTask = new Runnable() {
        @Override
        public void run() {
            if (!running) return;
            executor.execute(FeedPollService.this::checkBreakingOnce);
            SharedPreferences sp = getSharedPreferences(MainActivity.PREFS, MODE_PRIVATE);
            int mins = Math.max(1, sp.getInt(MainActivity.KEY_POLL_MINUTES, 1));
            handler.postDelayed(this, mins * 60_000L);
        }
    };

    @Override
    public void onCreate() {
        super.onCreate();
        ensureChannels(this);
        running = true;
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        Notification fg = buildForegroundNotification();
        startForeground(100, fg);
        handler.removeCallbacks(pollTask);
        handler.post(pollTask);
        return START_STICKY;
    }

    @Override
    public void onDestroy() {
        running = false;
        handler.removeCallbacks(pollTask);
        executor.shutdownNow();
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    public static void ensureChannels(Context ctx) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return;
        NotificationManager nm = (NotificationManager) ctx.getSystemService(NOTIFICATION_SERVICE);
        if (nm == null) return;

        NotificationChannel breaking = new NotificationChannel(
                CH_BREAKING, "重大突发消息实时推送", NotificationManager.IMPORTANCE_HIGH);
        breaking.setDescription("央视新闻、重大政经突发事件第一时间锁屏弹窗提醒");
        breaking.enableVibration(true);
        nm.createNotificationChannel(breaking);

        NotificationChannel status = new NotificationChannel(
                CH_STATUS, "后台实时监测保活", NotificationManager.IMPORTANCE_LOW);
        status.setDescription("维持红米 K70 后台低功耗监测重大消息");
        nm.createNotificationChannel(status);
    }

    private Notification buildForegroundNotification() {
        Intent open = new Intent(this, MainActivity.class);
        PendingIntent pi = PendingIntent.getActivity(
                this, 0, open, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        return new Notification.Builder(this, CH_STATUS)
                .setSmallIcon(R.drawable.ic_launcher)
                .setContentTitle("Omni情报站运行中")
                .setContentText("正在实时守护 17 大类资讯与重大突发雷达")
                .setContentIntent(pi)
                .setOngoing(true)
                .build();
    }

    public static void sendTestNotification(Context ctx) {
        ensureChannels(ctx);
        NotificationManager nm = (NotificationManager) ctx.getSystemService(NOTIFICATION_SERVICE);
        if (nm == null) return;
        Intent open = new Intent(ctx, MainActivity.class);
        PendingIntent pi = PendingIntent.getActivity(
                ctx, 999, open, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        Notification n = new Notification.Builder(ctx, CH_BREAKING)
                .setSmallIcon(R.drawable.ic_launcher)
                .setContentTitle("📡 Omni情报站｜红米 K70 推送测试成功")
                .setContentText("锁屏通知通道正常，重大突发消息将第一时间触达！")
                .setContentIntent(pi)
                .setAutoCancel(true)
                .build();
        nm.notify(999, n);
    }

    private void checkBreakingOnce() {
        SharedPreferences sp = getSharedPreferences(MainActivity.PREFS, MODE_PRIVATE);
        String base = sp.getString(MainActivity.KEY_BASE_URL, MainActivity.DEFAULT_BASE_URL);
        if (base == null || base.trim().isEmpty()) base = MainActivity.DEFAULT_BASE_URL;
        base = base.trim().replaceAll("/+$", "");

        String jsonStr = fetchUrl(base + "/data/feed.json");
        if (jsonStr == null) {
            jsonStr = fetchUrl(base + "/api/feed");
        }
        if (jsonStr == null) return;

        try {
            JSONObject root = new JSONObject(jsonStr);
            String genAt = root.optString("generated_at", "");
            String prevGen = sp.getString(KEY_LAST_GEN, "");
            if (!genAt.isEmpty() && !genAt.equals(prevGen)) {
                sp.edit().putString(KEY_LAST_GEN, genAt).apply();
                Intent updated = new Intent(ACTION_FEED_UPDATED);
                updated.setPackage(getPackageName());
                sendBroadcast(updated);
            }
            JSONArray breaking = root.optJSONArray("breaking");
            if (breaking == null || breaking.length() == 0) return;

            Set<String> seen = new HashSet<>(sp.getStringSet(KEY_SEEN_IDS, new HashSet<>()));
            boolean firstBootstrap = seen.isEmpty();
            NotificationManager nm = (NotificationManager) getSystemService(NOTIFICATION_SERVICE);
            int notified = 0;

            for (int i = 0; i < breaking.length(); i++) {
                JSONObject it = breaking.optJSONObject(i);
                if (it == null) continue;
                String id = it.optString("id", "");
                int prio = it.optInt("priority", 2);
                if (id.isEmpty() || seen.contains(id)) continue;
                seen.add(id);

                // Avoid flooding old items on very first app launch
                if (!firstBootstrap && prio <= 1 && notified < 3 && nm != null) {
                    String title = (prio == 0 ? "🚨【重大突发】" : "⚡【重要快讯】") + it.optString("title", "");
                    String body = it.optString("ai_insight", "");
                    if (body.isEmpty()) body = it.optString("summary", "");
                    Intent open = new Intent(this, MainActivity.class);
                    open.putExtra("open_url", base + "/#item=" + id);
                    PendingIntent pi = PendingIntent.getActivity(
                            this, id.hashCode(), open,
                            PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
                    Notification n = new Notification.Builder(this, CH_BREAKING)
                            .setSmallIcon(R.drawable.ic_launcher)
                            .setContentTitle(title)
                            .setContentText(body)
                            .setStyle(new Notification.BigTextStyle().bigText(body))
                            .setContentIntent(pi)
                            .setAutoCancel(true)
                            .build();
                    nm.notify(id.hashCode(), n);
                    notified++;
                }
            }

            // Cap stored IDs to prevent unbounded growth
            if (seen.size() > 150) {
                Set<String> trimmed = new HashSet<>();
                for (int i = 0; i < Math.min(breaking.length(), 40); i++) {
                    JSONObject it = breaking.optJSONObject(i);
                    if (it != null) trimmed.add(it.optString("id", ""));
                }
                seen = trimmed;
            }
            sp.edit().putStringSet(KEY_SEEN_IDS, seen).apply();
        } catch (Exception ignored) {
        }
    }

    private String fetchUrl(String urlStr) {
        HttpURLConnection conn = null;
        try {
            conn = (HttpURLConnection) new URL(urlStr).openConnection();
            conn.setConnectTimeout(8000);
            conn.setReadTimeout(8000);
            conn.setRequestProperty("User-Agent", "OmniInfoPulse-K70/1.0");
            if (conn.getResponseCode() != 200) return null;
            StringBuilder sb = new StringBuilder();
            try (BufferedReader br = new BufferedReader(
                    new InputStreamReader(conn.getInputStream(), StandardCharsets.UTF_8))) {
                String line;
                while ((line = br.readLine()) != null) sb.append(line);
            }
            return sb.toString();
        } catch (Exception ignored) {
            return null;
        } finally {
            if (conn != null) conn.disconnect();
        }
    }
}
