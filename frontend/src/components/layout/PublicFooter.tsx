"use client";

import { Footer } from "@/components/layout/Footer";

/**
 * Compatibility wrapper for pages that previously rendered a separate public footer.
 * All routes now share the same footer implementation as the home page.
 */
export function PublicFooter() {
  return <Footer />;
}
