import type { ConsoleError, ConsoleSnapshot } from "@/lib/robot-console-state";

type Translate = (key: string, options?: Record<string, string | number>) => string;

/** The connection line: a stream that stopped for good, else listening / offline / connecting. */
export function connectionText(state: Pick<ConsoleSnapshot, "connection" | "streamError">, t: Translate): string {
  if (state.streamError !== null) return t("robotConsole.connection.stopped");
  return t(`robotConsole.connection.${state.connection}`);
}

/** What the page reads out on a change: the connection, then the process running now. */
export function consoleAnnouncement(state: ConsoleSnapshot, t: Translate): string {
  const running = state.current
    ? t("robotConsole.process.running", { process: state.current.processName, run: state.current.runId })
    : t("robotConsole.process.none");
  return `${connectionText(state, t)}. ${running}`;
}

/** The Arabic sentence of an error; the API's own message is appended to a refused reserve. */
export function consoleErrorText(error: ConsoleError, t: Translate): string {
  const text = t(`robotConsole.error.${error.key}`, { run: error.run, process: error.process ?? "" });
  return error.detail ? `${text} ${error.detail}` : text;
}
