import { redirect } from "next/navigation";

/** Backward-compatible route; the trading-bot center now has an independent URL. */
export default function LegacyTradingBotRoute() {
  redirect("/trading-bot");
}
