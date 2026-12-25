import React from 'react';
import { AlertTriangle, RotateCcw } from 'lucide-react';

interface ErrorBoundaryProps {
  name?: string;
  children: React.ReactNode;
}

interface ErrorBoundaryState {
  error: Error | null;
}

export class ErrorBoundary extends React.Component<ErrorBoundaryProps, ErrorBoundaryState> {
  constructor(props: ErrorBoundaryProps) {
    super(props);
    this.state = { error: null };
  }

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return { error };
  }

  componentDidCatch(error: Error, info: React.ErrorInfo) {
    console.error(`[HOI4 Mod Studio] ErrorBoundary (${this.props.name || 'App'}):`, error, info);
  }

  render() {
    if (this.state.error) {
      return (
        <div
          role="alert"
          className="flex h-full w-full items-center justify-center bg-slate-950 p-6"
        >
          <div className="max-w-lg rounded-2xl border border-rose-500/40 bg-slate-900 p-6 shadow-2xl">
            <div className="flex items-center gap-3 text-rose-400">
              <AlertTriangle className="h-6 w-6 shrink-0" />
              <h2 className="text-base font-bold text-white">
                Помилка модуля{this.props.name ? ` «${this.props.name}»` : ''}
              </h2>
            </div>
            <p className="mt-2 text-xs text-slate-300">
              Сталася неочікувана помилка під час відображення. Інші вкладки редактора працюють
              стабільно.
            </p>
            <pre className="mt-3 max-h-40 overflow-auto rounded-lg border border-slate-800 bg-slate-950 p-3 font-mono text-[11px] text-rose-300">
              {this.state.error.message}
            </pre>
            <div className="mt-4 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => this.setState({ error: null })}
                className="inline-flex items-center gap-1.5 rounded-lg bg-amber-500 px-3.5 py-2 text-xs font-semibold text-slate-950 hover:bg-amber-400"
              >
                <RotateCcw className="h-3.5 w-3.5" />
                Спробувати знову
              </button>
            </div>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}
