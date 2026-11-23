import { Component, type ErrorInfo, type ReactNode } from "react";

/** Catches render errors so one broken widget never blanks the whole app. */
export class ErrorBoundary extends Component<{ children: ReactNode; resetKey?: string }, { error: Error | null }> {
  state = { error: null as Error | null };
  static getDerivedStateFromError(error: Error) { return { error }; }
  componentDidCatch(error: Error, info: ErrorInfo) { console.error("UI error", error, info.componentStack); }
  componentDidUpdate(prev: { resetKey?: string }) { if (prev.resetKey !== this.props.resetKey && this.state.error) this.setState({ error: null }); }
  render() {
    if (!this.state.error) return this.props.children;
    return (
      <div role="alert" className="mx-auto my-16 max-w-md rounded-2xl border border-rose-200 bg-white p-6 text-center shadow-card">
        <h2 className="text-lg font-bold">Something went wrong on this page</h2>
        <p className="mt-2 text-sm text-ink-500">Your data is safe. Try again, or go back to the previous page.</p>
        <div className="mt-4 flex justify-center gap-2">
          <button className="rounded-xl bg-royal-600 px-4 py-2 text-sm font-semibold text-white" onClick={() => this.setState({ error: null })}>Try again</button>
          <button className="rounded-xl border border-ink-200 px-4 py-2 text-sm font-semibold" onClick={() => history.back()}>Go back</button>
        </div>
      </div>
    );
  }
}
