import { render, screen } from "@testing-library/react";
import { renderMarkdown } from "./markdown";
import { inr, humanize, qsSafe, safeNext } from "./testables";
import { ErrorBoundary } from "@/components/ErrorBoundary";

describe("markdown renderer", () => {
  it("escapes raw HTML and scripts", () => {
    const out = renderMarkdown('Hello <script>alert(1)</script> <img src=x onerror=alert(1)>');
    expect(out).not.toContain("<script>");
    expect(out).not.toContain("<img");
    expect(out).toContain("&lt;script&gt;");
  });
  it("blocks javascript: links but keeps safe ones", () => {
    const out = renderMarkdown("[bad](javascript:alert(1)) [ok](https://mcc.nic.in) [in](/colleges)");
    expect(out).not.toContain('href="javascript');
    expect(out).toContain('href="https://mcc.nic.in" target="_blank" rel="noopener noreferrer nofollow"');
    expect(out).toContain('href="/colleges"');
  });
  it("renders headings and lists", () => {
    const out = renderMarkdown("## Title\n- a\n- b\n\n1. one");
    expect(out).toContain("<h2>Title</h2>");
    expect(out).toContain("<ul>\n<li>a</li>");
    expect(out).toContain("<ol>");
  });
});

describe("formatting", () => {
  it("formats paise as rupees", () => {
    expect(inr(299900)).toBe("₹2,999");
    expect(inr(null)).toBe("—");
    expect(humanize("pending_manual_review")).toBe("Pending Manual Review");
  });
  it("builds query strings without empty values", () => {
    expect(qsSafe({ a: "1", b: "", c: undefined, d: ["x", "y"] })).toBe("?a=1&d=x%2Cy");
  });
});

describe("ErrorBoundary", () => {
  it("shows a recovery UI instead of a blank page", () => {
    const Boom = () => { throw new Error("boom"); };
    const spy = vi.spyOn(console, "error").mockImplementation(() => {});
    render(<ErrorBoundary><Boom /></ErrorBoundary>);
    expect(screen.getByRole("alert")).toHaveTextContent("Something went wrong");
    spy.mockRestore();
  });
});

describe("post-login redirect", () => {
  it("allows same-site paths only", () => {
    expect(safeNext("/app/documents?x=1")).toBe("/app/documents?x=1");
    for (const bad of ["//evil.com", "https://evil.com", "/\\evil.com", "\\evil.com", "/ok\u0000", "javascript:alert(1)", null]) expect(safeNext(bad)).toBeNull();
  });
});
