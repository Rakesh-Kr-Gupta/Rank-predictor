import { useEffect, useRef, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Bot, MessageSquare, Mic, RotateCcw, Send, Sparkles, Volume2, X } from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Q } from "@/lib/queries";
import { cx } from "@/lib/format";
import { Markdown } from "@/lib/markdown";
import { Badge, Button } from "@/components/ui/core";
import { Spinner } from "@/components/ui/feedback";

type ChatMsg = { id: string; role: "user" | "assistant"; content: string; mode?: string; states?: string[] };
type SpeechRec = { lang: string; interimResults: boolean; start: () => void; onresult: (e: { results: { 0: { transcript: string } }[] }) => void; onerror: () => void; onend: () => void };

const QUICK_PROMPTS = [
  "MP me outside student ko private college milta hai?",
  "Rajasthan Round 1 vs Round 3 rule kya hai?",
  "UP open state private college rule?",
  "Central, Deemed, State Govt aur Private me farak?",
];

export function AiChatWidget() {
  const loc = useLocation();
  const { user } = useAuth();
  const ref = useQuery(Q.reference());
  const [open, setOpen] = useState(false);
  const [input, setInput] = useState("");
  const [listening, setListening] = useState(false);
  const [messages, setMessages] = useState<ChatMsg[]>([]);
  const bottomRef = useRef<HTMLDivElement>(null);

  // Detect state context when browsing /states/:slug
  const slugMatch = loc.pathname.match(/^\/states\/([a-z0-9-]+)$/);
  const contextState = slugMatch ? ref.data?.states.find((s) => s.slug === slugMatch[1])?.code : undefined;

  const askMut = useMutation({
    mutationFn: (text: string) =>
      api<{ reply: string; mode: string; states: string[] }>("/public/chat", {
        body: { message: text, state_code: contextState },
      }),
    onSuccess: (res) => {
      setMessages((m) => [
        ...m,
        { id: `a-${Date.now()}`, role: "assistant", content: res.reply, mode: res.mode, states: res.states },
      ]);
    },
    onError: (err: { message?: string }) => {
      setMessages((m) => [
        ...m,
        { id: `e-${Date.now()}`, role: "assistant", content: err?.message || "Abhi response nahi aa paya, dubara try karein." },
      ]);
    },
  });

  useEffect(() => {
    if (open) bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, open, askMut.isPending]);

  // Don't overlay the full-screen AI mentor page
  if (loc.pathname.startsWith("/app/mentor")) return null;

  const sendText = (raw: string) => {
    const q = raw.trim();
    if (!q || askMut.isPending) return;
    setInput("");
    setMessages((m) => [...m, { id: `u-${Date.now()}`, role: "user", content: q }]);
    askMut.mutate(q);
  };

  const SR =
    typeof window !== "undefined"
      ? ((window as unknown as { SpeechRecognition?: new () => SpeechRec; webkitSpeechRecognition?: new () => SpeechRec }).SpeechRecognition ??
        (window as unknown as { webkitSpeechRecognition?: new () => SpeechRec }).webkitSpeechRecognition)
      : undefined;

  const listen = () => {
    if (!SR) return;
    const r = new SR();
    r.lang = "en-IN";
    r.interimResults = false;
    r.onresult = (e) => setInput((t) => `${t} ${e.results[0][0].transcript}`.trim());
    r.onerror = () => setListening(false);
    r.onend = () => setListening(false);
    setListening(true);
    r.start();
  };

  const speak = (t: string) => {
    if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
    const u = new SpeechSynthesisUtterance(t.replace(/[*_#>`]/g, ""));
    u.lang = /[ऀ-ॿ]/.test(t) ? "hi-IN" : "en-IN";
    speechSynthesis.cancel();
    speechSynthesis.speak(u);
  };

  return (
    <div className="fixed bottom-4 right-4 z-30 print:hidden">
      {!open ? (
        <button
          type="button"
          onClick={() => setOpen(true)}
          aria-label="Open PraveshIQ AI Chatbot"
          className="group flex items-center gap-2.5 rounded-full bg-gradient-to-r from-royal-600 to-indigo-600 p-3 sm:px-4 text-sm font-bold text-white shadow-lift transition-transform hover:scale-[1.03] hover:from-royal-500 hover:to-indigo-500"
        >
          <span className="relative flex h-2.5 w-2.5">
            <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-300 opacity-75" />
            <span className="relative inline-flex h-2.5 w-2.5 rounded-full bg-emerald-400" />
          </span>
          <Bot className="h-5 w-5" />
          <span className="hidden sm:inline">Ask AI Bot</span>
        </button>
      ) : (
        <div className="flex h-[540px] max-h-[82vh] w-[360px] max-w-[calc(100vw-2rem)] flex-col overflow-hidden rounded-2xl border border-ink-200 bg-white shadow-2xl sm:w-[400px]">
          {/* Header */}
          <div className="flex items-center justify-between gap-2 bg-gradient-to-r from-ink-950 via-ink-900 to-royal-900 px-4 py-3 text-white">
            <div className="flex min-w-0 items-center gap-2.5">
              <div className="grid h-8 w-8 shrink-0 place-items-center rounded-xl bg-white/15">
                <Sparkles className="h-4 w-4 text-saffron-300" />
              </div>
              <div className="min-w-0">
                <p className="truncate text-sm font-bold leading-tight">PraveshIQ AI Chatbot</p>
                <p className="truncate text-[11px] text-royal-200">36 State Rule Books &amp; NEET Guidance</p>
              </div>
            </div>
            <div className="flex shrink-0 items-center gap-1">
              {user?.permissions.includes("portal:student") && (
                <Link
                  to="/app/mentor"
                  onClick={() => setOpen(false)}
                  className="rounded-lg bg-white/10 px-2 py-1 text-[11px] font-semibold text-white hover:bg-white/20"
                >
                  Full Mentor
                </Link>
              )}
              {messages.length > 0 && (
                <button
                  type="button"
                  onClick={() => setMessages([])}
                  aria-label="Clear chat"
                  className="rounded-lg p-1.5 text-ink-300 hover:bg-white/10 hover:text-white"
                >
                  <RotateCcw className="h-4 w-4" />
                </button>
              )}
              <button
                type="button"
                onClick={() => setOpen(false)}
                aria-label="Close chat"
                className="rounded-lg p-1.5 text-ink-300 hover:bg-white/10 hover:text-white"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          </div>

          {/* Messages */}
          <div className="flex-1 space-y-3 overflow-y-auto bg-ink-50/40 p-3.5 text-sm">
            {messages.length === 0 ? (
              <div className="space-y-3 pt-1">
                <div className="rounded-2xl border border-ink-100 bg-white p-3.5 shadow-sm">
                  <div className="flex items-center gap-2 font-semibold text-ink-900">
                    <MessageSquare className="h-4 w-4 text-royal-600" />
                    <span>Namaste! Poocho jo jaanna hai</span>
                  </div>
                  <p className="mt-1 text-xs text-ink-600">
                    Hinglish, Hindi ya English me kisi bhi state ke quota, domicile, Round 1/2/3, NRI ya 4 college categories ke baare me pooch sakte ho.
                  </p>
                </div>
                <div className="space-y-1.5">
                  <p className="px-1 text-[11px] font-semibold uppercase tracking-wider text-ink-400">Try asking</p>
                  {QUICK_PROMPTS.map((q) => (
                    <button
                      key={q}
                      type="button"
                      onClick={() => sendText(q)}
                      className="block w-full rounded-xl border border-ink-200 bg-white px-3 py-2 text-left text-xs font-medium text-ink-700 transition hover:border-royal-400 hover:bg-royal-50/50"
                    >
                      {q}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              messages.map((m) => (
                <div key={m.id} className={cx("flex", m.role === "user" ? "justify-end" : "justify-start")}>
                  <div
                    className={cx(
                      "max-w-[88%] rounded-2xl px-3.5 py-2.5",
                      m.role === "user"
                        ? "bg-royal-600 text-white"
                        : "border border-ink-200 bg-white text-ink-800 shadow-sm"
                    )}
                  >
                    {m.role === "user" ? (
                      <p className="whitespace-pre-wrap text-[13px]">{m.content}</p>
                    ) : (
                      <>
                        <Markdown source={m.content} className="prose-piq text-[13px] [&_p]:my-1 [&_ul]:my-1 [&_h3]:text-sm [&_h3]:font-bold" />
                        <div className="mt-2 flex items-center justify-between gap-2 border-t border-ink-100 pt-1.5">
                          <Badge tone={m.mode === "ai_grounded" ? "green" : "royal"}>
                            {m.mode === "ai_grounded" ? "AI + Rule Book" : "Verified Rule Book"}
                          </Badge>
                          <button
                            type="button"
                            onClick={() => speak(m.content)}
                            aria-label="Read aloud"
                            className="rounded p-1 text-ink-400 hover:bg-ink-100 hover:text-ink-700"
                          >
                            <Volume2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      </>
                    )}
                  </div>
                </div>
              ))
            )}
            {askMut.isPending && (
              <div className="flex items-center gap-2 px-1 text-xs text-ink-500">
                <Spinner className="h-3.5 w-3.5" /> Checking state rule books…
              </div>
            )}
            <div ref={bottomRef} />
          </div>

          {/* Input */}
          <form
            className="flex items-center gap-1.5 border-t border-ink-200 bg-white p-2.5"
            onSubmit={(e) => {
              e.preventDefault();
              sendText(input);
            }}
          >
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder={contextState ? `Ask about ${contextState} or any state…` : "Ask about MP, UP, RJ, NRI, AIQ…"}
              maxLength={2000}
              className="input h-10 flex-1 text-xs"
            />
            {SR && (
              <Button
                type="button"
                size="sm"
                variant="secondary"
                aria-label="Voice input"
                onClick={listen}
                className={listening ? "ring-2 ring-rose-400" : ""}
              >
                <Mic className="h-4 w-4" />
              </Button>
            )}
            <Button type="submit" size="sm" aria-label="Send" loading={askMut.isPending} disabled={!input.trim()}>
              <Send className="h-4 w-4" />
            </Button>
          </form>
        </div>
      )}
    </div>
  );
}
