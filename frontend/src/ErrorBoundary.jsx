import { Component } from "react";

// If a page crashes (bad data, an old cached script after a deploy), show a way out
// instead of a blank screen.
export default class ErrorBoundary extends Component {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  componentDidCatch(error) {
    console.error(error);
  }

  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <div className="wrap py-24">
        <p className="serif text-3xl">Something went wrong on this page.</p>
        <p className="muted">The site may have just been updated. Reloading usually fixes it.</p>
        <p className="flex gap-6">
          <button className="plain-btn link" onClick={() => window.location.reload()}>Reload</button>
          <a className="link" href="/">See all cities</a>
        </p>
      </div>
    );
  }
}
