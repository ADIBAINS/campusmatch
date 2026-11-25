import type { Metadata } from "next";
import { AuthForm } from "../auth-form";

export const metadata: Metadata = { title: "Unsubscribe from email alerts" };

export default function UnsubscribePage() {
  return <AuthForm view="unsubscribe"/>;
}
