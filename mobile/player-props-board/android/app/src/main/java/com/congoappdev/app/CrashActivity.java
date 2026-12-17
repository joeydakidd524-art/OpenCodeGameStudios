package com.congoappdev.app;

import android.app.Activity;
import android.os.Bundle;
import android.widget.ScrollView;
import android.widget.TextView;

/** Shows an uncaught exception trace on screen so it can be screenshotted without a computer. */
public class CrashActivity extends Activity {
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        String trace = getIntent() != null ? getIntent().getStringExtra("trace") : null;
        ScrollView sv = new ScrollView(this);
        TextView tv = new TextView(this);
        tv.setText(trace == null || trace.isEmpty() ? "Unknown crash" : trace);
        tv.setTextIsSelectable(true);
        tv.setTextSize(10);
        sv.addView(tv);
        setContentView(sv);
    }
}
