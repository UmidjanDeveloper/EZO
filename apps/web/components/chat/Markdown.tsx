"use client";

import { isValidElement, memo, type ReactNode } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

/** The text of an official act block (```lexuz … ```), when this <pre> holds one. */
function officialText(children: ReactNode): string | null {
  if (!isValidElement<{ className?: string; children?: ReactNode }>(children)) return null;
  const { className, children: inner } = children.props;
  if (!className?.split(" ").includes("language-lexuz")) return null;
  const text = Array.isArray(inner) ? inner.join("") : String(inner ?? "");
  return text.replace(/\n$/, "");
}

/** Renders model output as Markdown. Raw HTML is never rendered. An official act's text
 * (```lexuz) is shown exactly as written: no list renumbering, no emphasis, every period
 * and comma kept. */
export const Markdown = memo(function Markdown({ text }: { text: string }) {
  return (
    <div className="prose-ezo">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          a: ({ href, children }) => (
            <a href={href} target="_blank" rel="noopener noreferrer nofollow">
              {children}
            </a>
          ),
          pre: ({ children }) => {
            const official = officialText(children);
            if (official === null) return <pre>{children}</pre>;
            return (
              <blockquote className="official-text" data-testid="official-text">
                {official}
              </blockquote>
            );
          },
        }}
      >
        {text}
      </ReactMarkdown>
    </div>
  );
});
