import type { Metadata } from "next";
import { Roboto } from "next/font/google";
import "./globals.css";
import { Providers } from "./providers";
import { AppRail } from "@/components/AppRail";

const roboto = Roboto({ subsets: ["latin"], weight: ["400", "500", "700"], variable: "--font-roboto" });

export const metadata: Metadata = {
  title: "Loop Runner",
  description: "Fixes you can see, and trust: Loop Runner keeps fixing until your check passes, has every fix reviewed, and asks you before anything reaches your repo.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={roboto.variable}>
      <body className="min-h-screen font-sans antialiased">
        <Providers>
          <AppRail>{children}</AppRail>
        </Providers>
      </body>
    </html>
  );
}
