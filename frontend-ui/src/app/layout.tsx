import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Border Surveillance Command Center",
  description: "AI-powered real-time threat detection system - Smart India Hackathon 2026",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="antialiased">
        {children}
      </body>
    </html>
  );
}
