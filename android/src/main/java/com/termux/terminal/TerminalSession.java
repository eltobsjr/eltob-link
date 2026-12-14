package com.termux.terminal;

/*
 * Modificado para o Eltob Link a partir do terminal-emulator do Termux v0.118.3 (Apache 2.0):
 * em vez de abrir um processo no celular, a sessão troca bytes com quem implementa Transport
 * (o terminal do PC, pela rede). JNI.java foi removido.
 */

/** O emulador de um terminal que roda em outro lugar. Tudo aqui acontece na thread principal. */
public final class TerminalSession extends TerminalOutput {

    /** O outro lado do terminal. */
    public interface Transport {
        /** O tamanho ficou conhecido (a primeira vez) ou mudou. */
        void resize(int columns, int rows);

        /** O que o emulador quer mandar: teclas, colagem e respostas ao programa. */
        void send(byte[] data, int offset, int count);
    }

    private final Transport mTransport;
    private final TerminalSessionClient mClient;
    private final Integer mTranscriptRows;
    private final byte[] mUtf8InputBuffer = new byte[5];
    private TerminalEmulator mEmulator;

    public TerminalSession(Transport transport, Integer transcriptRows, TerminalSessionClient client) {
        mTransport = transport;
        mTranscriptRows = transcriptRows;
        mClient = client;
    }

    public void updateSize(int columns, int rows, int cellWidthPixels, int cellHeightPixels) {
        if (mEmulator == null)
            mEmulator = new TerminalEmulator(this, columns, rows, cellWidthPixels, cellHeightPixels, mTranscriptRows, mClient);
        else
            mEmulator.resize(columns, rows, cellWidthPixels, cellHeightPixels);
        mTransport.resize(columns, rows);
    }

    /** Saída que chegou do outro lado. */
    public void feed(byte[] data) {
        if (mEmulator == null) return;
        mEmulator.append(data, data.length);
        mClient.onTextChanged(this);
    }

    @Override
    public void write(byte[] data, int offset, int count) {
        mTransport.send(data, offset, count);
    }

    /** Write the Unicode code point to the terminal encoded in UTF-8. */
    public void writeCodePoint(boolean prependEscape, int codePoint) {
        if (codePoint > 1114111 || (codePoint >= 0xD800 && codePoint <= 0xDFFF)) return;
        int length = 0;
        if (prependEscape) mUtf8InputBuffer[length++] = 27;
        byte[] encoded = new String(Character.toChars(codePoint)).getBytes(java.nio.charset.StandardCharsets.UTF_8);
        System.arraycopy(encoded, 0, mUtf8InputBuffer, length, encoded.length);
        write(mUtf8InputBuffer, 0, length + encoded.length);
    }

    public TerminalEmulator getEmulator() {
        return mEmulator;
    }

    public String getTitle() {
        return mEmulator == null ? null : mEmulator.getTitle();
    }

    @Override
    public void titleChanged(String oldTitle, String newTitle) {
        mClient.onTitleChanged(this);
    }

    @Override
    public void onCopyTextToClipboard(String text) {
        mClient.onCopyTextToClipboard(this, text);
    }

    @Override
    public void onPasteTextFromClipboard() {
        mClient.onPasteTextFromClipboard(this);
    }

    @Override
    public void onBell() {
        mClient.onBell(this);
    }

    @Override
    public void onColorsChanged() {
        mClient.onColorsChanged(this);
    }
}
