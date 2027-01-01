package com.gdc0069.omniinfopulse;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.os.Build;
import android.os.Bundle;
import android.text.InputType;
import android.view.Gravity;
import android.view.ViewGroup;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;

public class MainActivity extends Activity {
    public static final String PREFS = "omni_k70_prefs";
    public static final String KEY_BASE_URL = "base_url";
    public static final String KEY_POLL_ENABLED = "poll_enabled";
    public static final String KEY_POLL_MINUTES = "poll_minutes";
    public static final String DEFAULT_BASE_URL = "https://gdc0069.github.io/omni-info-pulse";

    private WebView webView;
    private final BroadcastReceiver feedUpdateReceiver = new BroadcastReceiver() {
        @Override
        public void onReceive(Context context, Intent intent) {
            triggerWebLiveRefresh();
        }
    };

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(Color.parseColor("#0F172A"));

        // Slim native control bar for Redmi K70
        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        bar.setGravity(Gravity.CENTER_VERTICAL);
        bar.setPadding(24, 16, 16, 12);
        bar.setBackgroundColor(Color.parseColor("#0F172A"));

        TextView title = new TextView(this);
        title.setText("📡 Omni情报站 · 红米K70实时端");
        title.setTextColor(Color.WHITE);
        title.setTextSize(14f);
        LinearLayout.LayoutParams tp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        bar.addView(title, tp);

        Button btnTest = makeBarButton("🔔 测试");
        btnTest.setOnClickListener(v -> {
            FeedPollService.sendTestNotification(this);
            Toast.makeText(this, "已发送红米 K70 锁屏测试通知", Toast.LENGTH_SHORT).show();
        });
        bar.addView(btnTest);

        Button btnCfg = makeBarButton("⚙️ 推送");
        btnCfg.setOnClickListener(v -> openConfigDialog());
        bar.addView(btnCfg);

        root.addView(bar, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        webView = new WebView(this);
        WebSettings ws = webView.getSettings();
        ws.setJavaScriptEnabled(true);
        ws.setDomStorageEnabled(true);
        ws.setDatabaseEnabled(true);
        ws.setCacheMode(WebSettings.LOAD_DEFAULT);
        ws.setMixedContentMode(WebSettings.MIXED_CONTENT_COMPATIBILITY_MODE);
        webView.setWebChromeClient(new WebChromeClient());
        webView.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                String host = request.getUrl().getHost();
                String baseHost = android.net.Uri.parse(getBaseUrl()).getHost();
                if (host != null && host.equalsIgnoreCase(baseHost)) {
                    return false;
                }
                Intent ext = new Intent(Intent.ACTION_VIEW, request.getUrl());
                try {
                    startActivity(ext);
                    return true;
                } catch (Exception ignored) {
                    return false;
                }
            }
        });
        root.addView(webView, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));

        setContentView(root);
        requestNotificationPermission();
        loadUrlFromIntent(getIntent());
        syncBackgroundService();
    }

    @Override
    protected void onResume() {
        super.onResume();
        IntentFilter filter = new IntentFilter(FeedPollService.ACTION_FEED_UPDATED);
        if (Build.VERSION.SDK_INT >= 33) {
            registerReceiver(feedUpdateReceiver, filter, Context.RECEIVER_NOT_EXPORTED);
        } else {
            registerReceiver(feedUpdateReceiver, filter);
        }
        triggerWebLiveRefresh();
    }

    @Override
    protected void onPause() {
        try {
            unregisterReceiver(feedUpdateReceiver);
        } catch (Exception ignored) {}
        super.onPause();
    }

    private void triggerWebLiveRefresh() {
        if (webView != null) {
            webView.post(() -> webView.evaluateJavascript(
                    "if (window.omniAutoRefresh) window.omniAutoRefresh();", null));
        }
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        loadUrlFromIntent(intent);
    }

    private Button makeBarButton(String label) {
        Button b = new Button(this);
        b.setText(label);
        b.setTextSize(12f);
        b.setTextColor(Color.WHITE);
        b.setBackgroundColor(Color.parseColor("#1E293B"));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.leftMargin = 10;
        b.setLayoutParams(lp);
        b.setPadding(18, 6, 18, 6);
        return b;
    }

    private String getBaseUrl() {
        SharedPreferences sp = getSharedPreferences(PREFS, MODE_PRIVATE);
        String url = sp.getString(KEY_BASE_URL, DEFAULT_BASE_URL);
        if (url == null || url.trim().isEmpty()) {
            return DEFAULT_BASE_URL;
        }
        return url.trim().replaceAll("/+$", "");
    }

    private void loadUrlFromIntent(Intent intent) {
        String deepUrl = intent != null ? intent.getStringExtra("open_url") : null;
        if (deepUrl != null && !deepUrl.isEmpty()) {
            webView.loadUrl(deepUrl);
        } else {
            webView.loadUrl(getBaseUrl() + "/");
        }
    }

    private void requestNotificationPermission() {
        if (Build.VERSION.SDK_INT >= 33) {
            if (checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
                requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, 1001);
            }
        }
    }

    private void syncBackgroundService() {
        SharedPreferences sp = getSharedPreferences(PREFS, MODE_PRIVATE);
        boolean enabled = sp.getBoolean(KEY_POLL_ENABLED, true);
        Intent svc = new Intent(this, FeedPollService.class);
        if (enabled) {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                startForegroundService(svc);
            } else {
                startService(svc);
            }
        } else {
            stopService(svc);
        }
    }

    private void openConfigDialog() {
        SharedPreferences sp = getSharedPreferences(PREFS, MODE_PRIVATE);
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(44, 24, 44, 10);

        TextView t1 = new TextView(this);
        t1.setText("情报站地址（GitHub Pages 或 自建云服务器）");
        box.addView(t1);

        EditText urlEdit = new EditText(this);
        urlEdit.setText(getBaseUrl());
        urlEdit.setSingleLine(true);
        box.addView(urlEdit);

        TextView t2 = new TextView(this);
        t2.setText("后台实时监测间隔（分钟，默认 1 分钟）");
        box.addView(t2);

        EditText minEdit = new EditText(this);
        minEdit.setInputType(InputType.TYPE_CLASS_NUMBER);
        minEdit.setText(String.valueOf(sp.getInt(KEY_POLL_MINUTES, 1)));
        box.addView(minEdit);

        CheckBox enablePoll = new CheckBox(this);
        enablePoll.setText("开启后台常驻监测重大消息（原生锁屏弹窗）");
        enablePoll.setChecked(sp.getBoolean(KEY_POLL_ENABLED, true));
        box.addView(enablePoll);

        new AlertDialog.Builder(this)
                .setTitle("红米 K70 推送与地址设置")
                .setView(box)
                .setPositiveButton("保存并刷新", (d, w) -> {
                    int mins = 1;
                    try {
                        mins = Math.max(1, Integer.parseInt(minEdit.getText().toString().trim()));
                    } catch (Exception ignored) {}
                    sp.edit()
                            .putString(KEY_BASE_URL, urlEdit.getText().toString().trim())
                            .putInt(KEY_POLL_MINUTES, mins)
                            .putBoolean(KEY_POLL_ENABLED, enablePoll.isChecked())
                            .apply();
                    syncBackgroundService();
                    webView.loadUrl(getBaseUrl() + "/");
                    Toast.makeText(this, "设置已保存", Toast.LENGTH_SHORT).show();
                })
                .setNegativeButton("取消", null)
                .show();
    }

    @Override
    public void onBackPressed() {
        if (webView != null && webView.canGoBack()) {
            webView.goBack();
        } else {
            super.onBackPressed();
        }
    }
}
