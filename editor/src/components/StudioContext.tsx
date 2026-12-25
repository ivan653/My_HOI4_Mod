import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import { CheckCircle2, AlertCircle, Info, X, AlertTriangle } from 'lucide-react';

type ToastKind = 'success' | 'error' | 'info';

interface ToastItem {
  id: number;
  kind: ToastKind;
  message: string;
}

interface ConfirmOptions {
  title: string;
  message: string;
  confirmLabel?: string;
  danger?: boolean;
}

interface PromptOptions {
  title: string;
  message?: string;
  defaultValue?: string;
  placeholder?: string;
  pattern?: RegExp;
  patternError?: string;
}

interface StudioContextValue {
  notify: (message: string, kind?: ToastKind) => void;
  confirmDialog: (opts: ConfirmOptions) => Promise<boolean>;
  promptDialog: (opts: PromptOptions) => Promise<string | null>;
  dirtyTabs: Record<string, boolean>;
  setTabDirty: (tabId: string, dirty: boolean) => void;
}

const StudioContext = createContext<StudioContextValue | null>(null);

export function useStudio() {
  const ctx = useContext(StudioContext);
  if (!ctx) throw new Error('useStudio must be used inside StudioProvider');
  return ctx;
}

export function useCtrlS(onSave: () => void, enabled = true) {
  const ref = useRef(onSave);
  ref.current = onSave;
  useEffect(() => {
    if (!enabled) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
        e.preventDefault();
        ref.current();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [enabled]);
}

export const StudioProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const [dirtyTabs, setDirtyTabs] = useState<Record<string, boolean>>({});
  const nextId = useRef(1);

  const setTabDirty = useCallback((tabId: string, dirty: boolean) => {
    setDirtyTabs((prev) => {
      if (Boolean(prev[tabId]) === dirty) return prev;
      return { ...prev, [tabId]: dirty };
    });
  }, []);

  const [confirmState, setConfirmState] = useState<{
    opts: ConfirmOptions;
    resolve: (v: boolean) => void;
  } | null>(null);

  const [promptState, setPromptState] = useState<{
    opts: PromptOptions;
    value: string;
    error: string | null;
    resolve: (v: string | null) => void;
  } | null>(null);

  const notify = useCallback((message: string, kind: ToastKind = 'info') => {
    const id = nextId.current++;
    setToasts((prev) => [...prev.slice(-4), { id, kind, message }]);
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 4200);
  }, []);

  const confirmDialog = useCallback((opts: ConfirmOptions) => {
    return new Promise<boolean>((resolve) => {
      setConfirmState({ opts, resolve });
    });
  }, []);

  const promptDialog = useCallback((opts: PromptOptions) => {
    return new Promise<string | null>((resolve) => {
      setPromptState({
        opts,
        value: opts.defaultValue ?? '',
        error: null,
        resolve,
      });
    });
  }, []);

  // Close active modal on Escape
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        if (promptState) {
          promptState.resolve(null);
          setPromptState(null);
        } else if (confirmState) {
          confirmState.resolve(false);
          setConfirmState(null);
        }
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [confirmState, promptState]);

  const submitPrompt = () => {
    if (!promptState) return;
    const val = promptState.value.trim();
    if (promptState.opts.pattern && !promptState.opts.pattern.test(val)) {
      setPromptState({
        ...promptState,
        error: promptState.opts.patternError || 'Некоректний формат значення',
      });
      return;
    }
    promptState.resolve(val || null);
    setPromptState(null);
  };

  return (
    <StudioContext.Provider value={{ notify, confirmDialog, promptDialog, dirtyTabs, setTabDirty }}>
      {children}

      {/* Toast Stack */}
      <div
        aria-live="polite"
        className="pointer-events-none fixed bottom-4 right-4 z-[90] flex w-80 max-w-[92vw] flex-col gap-2"
      >
        {toasts.map((t) => (
          <div
            key={t.id}
            role="status"
            className={`pointer-events-auto flex items-start gap-2.5 rounded-xl border px-3.5 py-2.5 text-xs shadow-2xl backdrop-blur-md transition ${
              t.kind === 'success'
                ? 'border-emerald-500/40 bg-slate-900/95 text-emerald-200'
                : t.kind === 'error'
                ? 'border-rose-500/40 bg-slate-900/95 text-rose-200'
                : 'border-amber-500/40 bg-slate-900/95 text-slate-100'
            }`}
          >
            {t.kind === 'success' ? (
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />
            ) : t.kind === 'error' ? (
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
            ) : (
              <Info className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
            )}
            <span className="flex-1 leading-relaxed">{t.message}</span>
            <button
              type="button"
              aria-label="Закрити сповіщення"
              onClick={() => setToasts((prev) => prev.filter((x) => x.id !== t.id))}
              className="rounded p-0.5 text-slate-400 hover:bg-slate-800 hover:text-white"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        ))}
      </div>

      {/* Accessible Confirm Dialog */}
      {confirmState && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="studio-confirm-title"
          className="fixed inset-0 z-[100] flex items-center justify-center bg-black/70 p-4 backdrop-blur-xs"
        >
          <div className="w-full max-w-md rounded-2xl border border-slate-700 bg-slate-900 p-5 shadow-2xl">
            <div className="flex items-start gap-3">
              <AlertTriangle
                className={`mt-0.5 h-5 w-5 shrink-0 ${
                  confirmState.opts.danger ? 'text-rose-400' : 'text-amber-400'
                }`}
              />
              <div>
                <h3 id="studio-confirm-title" className="text-sm font-bold text-white">
                  {confirmState.opts.title}
                </h3>
                <p className="mt-1.5 text-xs leading-relaxed text-slate-300">
                  {confirmState.opts.message}
                </p>
              </div>
            </div>
            <div className="mt-5 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => {
                  confirmState.resolve(false);
                  setConfirmState(null);
                }}
                className="rounded-lg border border-slate-700 bg-slate-800 px-3.5 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700"
              >
                Скасувати
              </button>
              <button
                type="button"
                autoFocus
                onClick={() => {
                  confirmState.resolve(true);
                  setConfirmState(null);
                }}
                className={`rounded-lg px-3.5 py-1.5 text-xs font-semibold text-white ${
                  confirmState.opts.danger
                    ? 'bg-rose-600 hover:bg-rose-500'
                    : 'bg-amber-500 text-slate-950 hover:bg-amber-400'
                }`}
              >
                {confirmState.opts.confirmLabel || 'Підтвердити'}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Accessible Prompt Dialog */}
      {promptState && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="studio-prompt-title"
          className="fixed inset-0 z-[100] flex items-center justify-center bg-black/70 p-4 backdrop-blur-xs"
        >
          <div className="w-full max-w-md rounded-2xl border border-slate-700 bg-slate-900 p-5 shadow-2xl">
            <h3 id="studio-prompt-title" className="text-sm font-bold text-white">
              {promptState.opts.title}
            </h3>
            {promptState.opts.message && (
              <p className="mt-1 text-xs text-slate-400">{promptState.opts.message}</p>
            )}
            <input
              type="text"
              autoFocus
              value={promptState.value}
              placeholder={promptState.opts.placeholder}
              onChange={(e) =>
                setPromptState({ ...promptState, value: e.target.value, error: null })
              }
              onKeyDown={(e) => {
                if (e.key === 'Enter') submitPrompt();
              }}
              className="mt-3 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white focus:border-amber-500 focus:outline-none"
            />
            {promptState.error && (
              <div className="mt-1.5 text-[11px] text-rose-400">{promptState.error}</div>
            )}
            <div className="mt-4 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => {
                  promptState.resolve(null);
                  setPromptState(null);
                }}
                className="rounded-lg border border-slate-700 bg-slate-800 px-3.5 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700"
              >
                Скасувати
              </button>
              <button
                type="button"
                onClick={submitPrompt}
                className="rounded-lg bg-amber-500 px-3.5 py-1.5 text-xs font-semibold text-slate-950 hover:bg-amber-400"
              >
                Створити
              </button>
            </div>
          </div>
        </div>
      )}
    </StudioContext.Provider>
  );
};
