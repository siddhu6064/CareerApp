"use client";

/**
 * DesktopBYOKCard — shown in Settings when APPNAME_BUILD_TARGET=desktop.
 * Lets users store their own Anthropic and/or DeepSeek API keys,
 * then choose which provider to use.
 *
 * Provider cost reference:
 *   Anthropic:  Haiku $0.80/M in · $4.00/M out  |  Sonnet $3.00/M in · $15.00/M out
 *   DeepSeek:   Flash $0.14/M in · $0.28/M out   |  Pro    $0.435/M in · $0.87/M out
 */

import { useEffect, useState } from "react";
import { api } from "@/lib/api";

type Provider = "anthropic" | "deepseek";

interface KeyStatus {
  configured: boolean;
  masked_key: string | null;
}

interface ProviderInfo {
  provider: Provider;
  model_fast: string;
  model_quality: string;
}

export function DesktopBYOKCard() {
  // Only render in Tauri / desktop build
  if (typeof window === "undefined") return null;
  if (!(window as any).__TAURI__) return null;

  return <DesktopBYOKCardInner />;
}

function DesktopBYOKCardInner() {
  const [anthropicStatus, setAnthropicStatus] = useState<KeyStatus | null>(null);
  const [deepseekStatus, setDeepseekStatus]   = useState<KeyStatus | null>(null);
  const [providerInfo, setProviderInfo]        = useState<ProviderInfo | null>(null);

  const [anthropicInput, setAnthropicInput] = useState("");
  const [deepseekInput,  setDeepseekInput]  = useState("");

  const [busy, setBusy]     = useState<string | null>(null);
  const [flash, setFlash]   = useState<string | null>(null);
  const [err, setErr]       = useState<string | null>(null);

  async function load() {
    try {
      const [a, d, p] = await Promise.all([
        api.desktopGetAnthropicKeyStatus(),
        api.desktopGetDeepSeekKeyStatus(),
        api.desktopGetAiProvider(),
      ]);
      setAnthropicStatus(a);
      setDeepseekStatus(d);
      setProviderInfo(p);
    } catch { /* ignore on non-desktop */ }
  }

  useEffect(() => { void load(); }, []);

  function showFlash(msg: string) {
    setFlash(msg);
    setTimeout(() => setFlash(null), 2500);
  }

  async function saveKey(provider: Provider) {
    const key = provider === "anthropic" ? anthropicInput : deepseekInput;
    if (!key.trim()) return;
    setBusy(`save_${provider}`); setErr(null);
    try {
      await (provider === "anthropic"
        ? api.desktopSetAnthropicKey(key.trim())
        : api.desktopSetDeepSeekKey(key.trim()));
      if (provider === "anthropic") setAnthropicInput("");
      else setDeepseekInput("");
      await load();
      showFlash(`${provider === "anthropic" ? "Anthropic" : "DeepSeek"} key saved`);
    } catch (e: any) {
      setErr(e?.message ?? "Failed to save key");
    } finally { setBusy(null); }
  }

  async function deleteKey(provider: Provider) {
    setBusy(`del_${provider}`); setErr(null);
    try {
      await (provider === "anthropic"
        ? api.desktopDeleteAnthropicKey()
        : api.desktopDeleteDeepSeekKey());
      await load();
      showFlash(`${provider === "anthropic" ? "Anthropic" : "DeepSeek"} key removed`);
    } catch (e: any) {
      setErr(e?.message ?? "Failed to delete key");
    } finally { setBusy(null); }
  }

  async function switchProvider(to: Provider) {
    setBusy("switch"); setErr(null);
    try {
      await api.desktopSetAiProvider(to);
      await load();
      showFlash(`Switched to ${to === "anthropic" ? "Anthropic" : "DeepSeek"}`);
    } catch (e: any) {
      setErr(e?.message ?? "Failed to switch provider");
    } finally { setBusy(null); }
  }

  return (
    <section className="bg-white border border-[var(--color-border)] rounded-lg p-6 space-y-5">
      <div className="flex items-center justify-between">
        <h2 className="font-semibold">AI provider (desktop)</h2>
        {flash && <span className="text-xs text-green-600 font-medium">✓ {flash}</span>}
      </div>

      {err && (
        <div className="text-xs text-red-600 bg-red-50 border border-red-200 rounded p-2">{err}</div>
      )}

      {/* Provider selector */}
      {providerInfo && (
        <div className="space-y-2">
          <p className="text-xs text-[var(--color-ink-soft)] font-medium uppercase tracking-wide">Active provider</p>
          <div className="grid grid-cols-2 gap-2">
            {(["anthropic", "deepseek"] as Provider[]).map((p) => {
              const isActive = providerInfo.provider === p;
              const status = p === "anthropic" ? anthropicStatus : deepseekStatus;
              const canSwitch = status?.configured && !isActive;
              return (
                <button
                  key={p}
                  onClick={() => canSwitch && switchProvider(p)}
                  disabled={!canSwitch || busy === "switch"}
                  className={`p-3 rounded-lg border text-left transition-colors ${
                    isActive
                      ? "border-[var(--color-brand)] bg-[var(--color-brand-bg)]"
                      : canSwitch
                      ? "border-[var(--color-border)] hover:border-[var(--color-brand)] cursor-pointer"
                      : "border-[var(--color-border)] opacity-40 cursor-not-allowed"
                  }`}
                >
                  <div className="flex items-center gap-2 mb-1">
                    <span className="text-sm font-semibold">
                      {p === "anthropic" ? "Anthropic" : "DeepSeek"}
                    </span>
                    {isActive && (
                      <span className="text-xs px-1.5 py-0.5 bg-[var(--color-brand)] text-white rounded-full font-medium">
                        Active
                      </span>
                    )}
                  </div>
                  <div className="text-xs text-[var(--color-ink-soft)] space-y-0.5">
                    {p === "anthropic" ? (
                      <>
                        <div>Fast: Haiku 4.5 · $0.80/M in</div>
                        <div>Quality: Sonnet 4.6 · $3.00/M in</div>
                      </>
                    ) : (
                      <>
                        <div>Fast: V4 Flash · $0.14/M in 🔥</div>
                        <div>Quality: V4 Pro · $0.435/M in 🔥</div>
                      </>
                    )}
                  </div>
                </button>
              );
            })}
          </div>
          <p className="text-xs text-[var(--color-ink-soft)]">
            Using: <code className="font-mono bg-[var(--color-bg)] px-1 rounded">{providerInfo.model_fast}</code>{" "}
            + <code className="font-mono bg-[var(--color-bg)] px-1 rounded">{providerInfo.model_quality}</code>
          </p>
        </div>
      )}

      {/* Anthropic key */}
      <KeySection
        label="Anthropic API key"
        placeholder="sk-ant-api03-..."
        helpUrl="https://console.anthropic.com/api-keys"
        status={anthropicStatus}
        inputValue={anthropicInput}
        onInputChange={setAnthropicInput}
        onSave={() => saveKey("anthropic")}
        onDelete={() => deleteKey("anthropic")}
        saveBusy={busy === "save_anthropic"}
        deleteBusy={busy === "del_anthropic"}
      />

      {/* DeepSeek key */}
      <KeySection
        label="DeepSeek API key"
        placeholder="sk-..."
        helpUrl="https://platform.deepseek.com/api_keys"
        status={deepseekStatus}
        inputValue={deepseekInput}
        onInputChange={setDeepseekInput}
        onSave={() => saveKey("deepseek")}
        onDelete={() => deleteKey("deepseek")}
        saveBusy={busy === "save_deepseek"}
        deleteBusy={busy === "del_deepseek"}
        badge="~17× cheaper than Claude"
      />
    </section>
  );
}

function KeySection({
  label, placeholder, helpUrl, status, inputValue,
  onInputChange, onSave, onDelete, saveBusy, deleteBusy, badge,
}: {
  label: string;
  placeholder: string;
  helpUrl: string;
  status: KeyStatus | null;
  inputValue: string;
  onInputChange: (v: string) => void;
  onSave: () => void;
  onDelete: () => void;
  saveBusy: boolean;
  deleteBusy: boolean;
  badge?: string;
}) {
  return (
    <div className="space-y-2 border-t border-[var(--color-border)] pt-4">
      <div className="flex items-center gap-2">
        <p className="text-sm font-medium">{label}</p>
        {badge && (
          <span className="text-xs px-1.5 py-0.5 bg-green-50 text-green-700 border border-green-200 rounded-full font-medium">
            {badge}
          </span>
        )}
      </div>

      {status?.configured ? (
        <div className="flex items-center justify-between bg-[var(--color-bg)] rounded-lg px-3 py-2">
          <span className="text-sm font-mono text-[var(--color-ink-soft)]">
            {status.masked_key ?? "••••••••"}
          </span>
          <button
            onClick={onDelete}
            disabled={deleteBusy}
            className="text-xs text-red-500 hover:text-red-700 disabled:opacity-50"
          >
            {deleteBusy ? "Removing…" : "Remove"}
          </button>
        </div>
      ) : (
        <div className="flex gap-2">
          <input
            type="password"
            value={inputValue}
            onChange={(e) => onInputChange(e.target.value)}
            placeholder={placeholder}
            className="flex-1 px-3 py-2 text-sm border border-[var(--color-border)] rounded-lg focus:outline-none focus:border-[var(--color-brand)] font-mono"
          />
          <button
            onClick={onSave}
            disabled={saveBusy || !inputValue.trim()}
            className="px-4 py-2 text-sm bg-[var(--color-brand)] text-white rounded-lg font-medium disabled:opacity-50 hover:bg-[var(--color-brand-lt)]"
          >
            {saveBusy ? "Validating…" : "Save"}
          </button>
        </div>
      )}

      <p className="text-xs text-[var(--color-ink-soft)]">
        Get a key at{" "}
        <a href={helpUrl} target="_blank" rel="noreferrer"
          className="text-[var(--color-brand)] hover:underline">
          {helpUrl.replace("https://", "")}
        </a>
      </p>
    </div>
  );
}
