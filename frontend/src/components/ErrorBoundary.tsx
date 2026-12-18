import { Component, type ErrorInfo, type ReactNode } from 'react'

interface State {
  error: Error | null
}

/** Last line of defence: a render error shows a way out instead of a blank page. */
export class ErrorBoundary extends Component<{ children: ReactNode }, State> {
  state: State = { error: null }

  static getDerivedStateFromError(error: Error): State {
    return { error }
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error('ServeCheck crashed while rendering', error, info.componentStack)
  }

  render() {
    if (!this.state.error) return this.props.children
    return (
      <main className="mx-auto flex min-h-svh max-w-xl flex-col justify-center gap-4 px-6">
        <h1 className="type-wide text-2xl font-semibold">ServeCheck hit an error it could not recover from.</h1>
        <p className="text-muted-foreground">
          Reload the page to start again. If it keeps happening, open an issue with the message below and the steps that
          led to it.
        </p>
        <pre className="overflow-auto rounded-md border bg-muted p-3 text-xs">{this.state.error.message}</pre>
        <button
          type="button"
          className="w-fit rounded-md bg-primary px-4 py-2 text-sm text-primary-foreground"
          onClick={() => window.location.reload()}
        >
          Reload
        </button>
      </main>
    )
  }
}
