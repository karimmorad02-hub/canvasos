import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "CanvasOS – Time-Series Analytical Engine",
  description:
    "Edge-first, real-time time-series analytics platform with ADF/KPSS stationarity testing, " +
    "seasonal decomposition, ACF/PACF correlograms, and foundation-model forecasting.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <link
          href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=JetBrains+Mono:wght@400;500&display=swap"
          rel="stylesheet"
        />
      </head>
      <body className="bg-canvas-bg text-canvas-text antialiased">{children}</body>
    </html>
  );
}
