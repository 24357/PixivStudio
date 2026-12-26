import { Component, type ErrorInfo, type ReactNode } from "react";
import { CircleAlert } from "lucide-react";

interface ErrorBoundaryState {
  error: Error | null;
}

export class ErrorBoundary extends Component<
  { children: ReactNode },
  ErrorBoundaryState
> {
  state: ErrorBoundaryState = { error: null };

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("Pixiv Studio render error", error, info);
  }

  render() {
    if (this.state.error) {
      return (
        <div className="boot-screen">
          <div className="boot-icon boot-icon-error">
            <CircleAlert size={28} />
          </div>
          <h1>界面遇到了一个错误</h1>
          <p>{this.state.error.message}</p>
          <button type="button" className="btn btn-primary" onClick={() => window.location.reload()}>
            重新加载应用
          </button>
        </div>
      );
    }
    return this.props.children;
  }
}
