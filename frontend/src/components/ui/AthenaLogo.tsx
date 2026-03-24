import Image from "next/image";

interface AthenaLogoProps {
  className?: string;
}

export function AthenaLogo({ className = "h-8 w-auto" }: AthenaLogoProps) {
  return (
    <>
      {/* Light theme: primary (orange) logo */}
      <Image
        src="/branding/Logo/Primary/Web/athenarun-logo-primary-rgb.svg"
        alt="AthenaRun"
        width={160}
        height={32}
        className={`dark:hidden ${className}`}
        priority
      />
      {/* Dark theme: white logo */}
      <Image
        src="/branding/Logo/White/Web/athenarun-logo-white-rgb.svg"
        alt="AthenaRun"
        width={160}
        height={32}
        className={`hidden dark:block ${className}`}
        priority
      />
    </>
  );
}
