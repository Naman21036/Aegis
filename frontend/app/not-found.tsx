import Link from "next/link";

export default function NotFound() {
  return (
    <div className="grid min-h-screen place-items-center bg-canvas px-6 text-ink">
      <div className="max-w-md text-center">
        <p className="kicker">Missing route</p>
        <h1 className="mt-3 font-display text-5xl">This page is outside the console.</h1>
        <Link href="/dashboard/overview" className="mt-6 inline-flex rounded-full bg-brass px-4 py-2 text-sm text-[#1c1812]">
          Return to overview
        </Link>
      </div>
    </div>
  );
}
