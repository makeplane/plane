import { Outlet } from "react-router";
import type { Route } from "./+types/layout";

export const meta: Route.MetaFunction = () => [
  { title: "Terms of Service - Taskika" }, // i18n-ignore: rebranded product name
  { name: "description", content: "Terms of Service for Taskika." },
  { name: "robots", content: "index, follow" },
];

export default function TermsLayout() {
  return <Outlet />;
}
