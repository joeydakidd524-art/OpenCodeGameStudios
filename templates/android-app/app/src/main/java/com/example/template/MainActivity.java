package com.example.template;

import android.app.Activity;
import android.os.Bundle;
import android.widget.TextView;

/** Entry activity for the template app. */
public class MainActivity extends Activity {
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        TextView view = new TextView(this);
        view.setText("Hello from the Android app template");
        setContentView(view);
    }
}
