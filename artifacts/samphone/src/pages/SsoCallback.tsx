import { useEffect } from "react";
import { useLocation } from "wouter";

/** Legacy Clerk OAuth landing — website no longer uses Clerk; send users to JWT login. */
export default function SsoCallback() {
  const [, setLocation] = useLocation();
  useEffect(() => {
    setLocation("/login");
  }, [setLocation]);
  return (
    <div className="flex min-h-[50vh] items-center justify-center px-4 py-16">
      <p className="text-sm text-muted-foreground">Redirecting to login…</p>
    </div>
  );
}
