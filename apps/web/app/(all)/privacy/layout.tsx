import { Outlet } from "react-router";
import type { Route } from "./+types/layout";

export const meta: Route.MetaFunction = () => [
  { title: "Privacy Policy - Taskika" }, // i18n-ignore: rebranded product name
  { name: "description", content: "Privacy Policy for Taskika." },
  { name: "robots", content: "index, follow" },
];

export default function PrivacyLayout() {
  return <Outlet />;
}
