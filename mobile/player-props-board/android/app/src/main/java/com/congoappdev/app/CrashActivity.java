package com.congoappdev.app;

import android.app.Activity;
import android.os.Bundle;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

/** Shows an uncaught exception trace on screen so it can be screenshotted without a computer. */
public class CrashActivity extends Activity {
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        String trace = getIntent() != null ? getIntent().getStringExtra("trace") : null;
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(0xFF04050D);
        root.setPadding(24, 48, 24, 24);
        TextView tv = new TextView(this);
        tv.setText(trace == null || trace.isEmpty() ? "Unknown crash" : trace);
        tv.setTextColor(0xFFE3F2FF);
        tv.setTextIsSelectable(true);
        tv.setTextSize(10);
        ScrollView sv = new ScrollView(this);
        sv.addView(tv);
        root.addView(sv, new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f));
        Button back = new Button(this);
        back.setText("Back to CONGO");
        back.setOnClickListener(v -> finish());
        root.addView(back);
        setContentView(root);
    }
}
