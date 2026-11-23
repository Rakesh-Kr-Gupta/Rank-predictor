import { execSync } from "node:child_process";

/** Reset the isolated E2E database before every run so tests are repeatable. */
export default function globalSetup() {
  const cmd = process.env.E2E_RESET_CMD;
  if (cmd) execSync(cmd, { stdio: "inherit" });
}
