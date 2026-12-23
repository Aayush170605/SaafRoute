// If something in the page breaks, people see a sentence and a button. Without this, React leaves the page empty.
import { Component, type ReactNode } from "react";
import { DecodeButton } from "./ui/DecodeButton";
import { Logo } from "./ui/icons";

export class SafetyNet extends Component<{ children: ReactNode }, { broken: boolean }> {
  override state = { broken: false };
  static getDerivedStateFromError = () => ({ broken: true });

  override render() {
    if (!this.state.broken) return this.props.children;
    return (
      <main className="wait">
        <Logo />
        <p role="alert">Sorry, something broke on this page.</p>
        <DecodeButton kind="main" onClick={() => location.reload()}>Load it again</DecodeButton>
      </main>
    );
  }
}
