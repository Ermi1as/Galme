package com.bkledger.app

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.provider.Telephony
import android.webkit.WebView
import org.json.JSONObject

class SmsTransactionReceiver : BroadcastReceiver() {
    companion object {
        @Volatile
        var activeWebView: WebView? = null
        private const val PREFS = "bkledger_sms_queue"
        private const val KEY_QUEUE = "pending_sms"

        fun enqueueSms(context: Context, sender: String, body: String, ts: Long) {
            val prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            val existing = prefs.getString(KEY_QUEUE, "[]") ?: "[]"
            val arr = org.json.JSONArray(existing)
            val obj = JSONObject().apply {
                put("sender", sender)
                put("body", body)
                put("ts", ts)
            }
            arr.put(obj)
            prefs.edit().putString(KEY_QUEUE, arr.toString()).apply()
        }

        fun flushToWebView(context: Context, webView: WebView?) {
            val wv = webView ?: return
            val prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            val raw = prefs.getString(KEY_QUEUE, null) ?: return
            prefs.edit().remove(KEY_QUEUE).apply()
            val arr = org.json.JSONArray(raw)
            for (i in 0 until arr.length()) {
                val item = arr.getJSONObject(i)
                val s = JSONObject.quote(item.optString("sender"))
                val b = JSONObject.quote(item.optString("body"))
                val t = item.optLong("ts", System.currentTimeMillis())
                wv.post {
                    wv.evaluateJavascript("window.onNativeSmsReceived && window.onNativeSmsReceived($s, $b, $t);", null)
                }
            }
        }
    }

    override fun onReceive(context: Context, intent: Intent) {
        if (Telephony.Sms.Intents.SMS_RECEIVED_ACTION != intent.action) return
        val messages = Telephony.Sms.Intents.getMessagesFromIntent(intent) ?: return
        if (messages.isEmpty()) return

        val sender = messages[0].displayOriginatingAddress ?: ""
        val fullBody = messages.joinToString(separator = "") { it.messageBody ?: "" }.trim()
        val ts = messages[0].timestampMillis
        if (fullBody.isEmpty()) return

        val wv = activeWebView
        if (wv != null) {
            val s = JSONObject.quote(sender)
            val b = JSONObject.quote(fullBody)
            wv.post {
                wv.evaluateJavascript("window.onNativeSmsReceived && window.onNativeSmsReceived($s, $b, $ts);", null)
            }
        } else {
            enqueueSms(context, sender, fullBody, ts)
        }
    }
}
