package com.amgpickz.posts;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;

import java.io.File;
import java.io.FileNotFoundException;

/**
 * Read-only provider for the generated card images/reels, so the share sheet
 * (Facebook and friends) can open content:// URIs instead of file:// ones.
 */
public class CardsProvider extends ContentProvider {

    public static final String AUTHORITY = "com.amgpickz.posts.cards";

    @Override public boolean onCreate() { return true; }

    /** Maps a content:// URI to a file inside the cards folder, refusing traversal. */
    static File fileFor(Uri uri) {
        if (uri == null) return null;
        String name = uri.getLastPathSegment();
        if (name == null || name.isEmpty() || name.contains("/") || name.contains("..")) return null;
        File f = new File(MainActivity.CARDS_DIR, name);
        return f.isFile() ? f : null;
    }

    @Override public Cursor query(Uri uri, String[] projection, String selection,
                                  String[] args, String order) {
        File f = fileFor(uri);
        if (f == null) return null;
        if (projection == null) {
            projection = new String[] { OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE };
        }
        MatrixCursor c = new MatrixCursor(projection, 1);
        Object[] row = new Object[projection.length];
        for (int i = 0; i < projection.length; i++) {
            if (OpenableColumns.DISPLAY_NAME.equals(projection[i])) row[i] = f.getName();
            else if (OpenableColumns.SIZE.equals(projection[i])) row[i] = f.length();
            else row[i] = null;
        }
        c.addRow(row);
        return c;
    }

    @Override public String getType(Uri uri) {
        File f = fileFor(uri);
        if (f != null) {
            String n = f.getName().toLowerCase();
            if (n.endsWith(".mp4")) return "video/mp4";
            if (n.endsWith(".apk")) return "application/vnd.android.package-archive";
        }
        return "image/jpeg";
    }

    @Override public Uri insert(Uri uri, ContentValues values) { return null; }

    @Override public int delete(Uri uri, String selection, String[] args) { return 0; }

    @Override public int update(Uri uri, ContentValues values, String selection, String[] args) { return 0; }

    @Override public ParcelFileDescriptor openFile(Uri uri, String mode) throws FileNotFoundException {
        File f = fileFor(uri);
        if (f == null) throw new FileNotFoundException(String.valueOf(uri));
        return ParcelFileDescriptor.open(f, ParcelFileDescriptor.MODE_READ_ONLY);
    }
}
