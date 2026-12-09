import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { Markdown } from "./Markdown";

const article = [
  "3-modda. Asosiy tamoyillar",
  "Quyidagilar:",
  "1) qonuniylik;",
  "2) ochiqlik, shaffoflik va *xolislik*.",
].join("\n");

describe("Markdown", () => {
  it("shows an official act's text exactly, with no Markdown changes", () => {
    const html = renderToStaticMarkup(
      <Markdown text={"Javob [1].\n\n```lexuz\n" + article + "\n```\n\nManba: https://lex.uz/docs/1"} />,
    );
    expect(html).toContain('data-testid="official-text"');
    expect(html).toContain(
      "3-modda. Asosiy tamoyillar\nQuyidagilar:\n1) qonuniylik;\n2) ochiqlik, shaffoflik va *xolislik*.",
    );
    expect(html).not.toContain("<ol");
    expect(html).not.toContain("<em>");
  });

  it("keeps other code blocks as code", () => {
    const html = renderToStaticMarkup(<Markdown text={"```js\nlet a = 1;\n```"} />);
    expect(html).toContain("<pre><code");
    expect(html).not.toContain("official-text");
  });
});
