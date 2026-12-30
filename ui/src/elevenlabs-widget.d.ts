declare module "@elevenlabs/convai-widget-embed";

declare namespace React.JSX {
  interface IntrinsicElements {
    "elevenlabs-convai": import("react").DetailedHTMLProps<
      import("react").HTMLAttributes<HTMLElement>,
      HTMLElement
    > & { "agent-id"?: string };
  }
}
