"use client";
import { useEffect, useRef } from "react";
import { connectWorkspace } from "./controller";
import { shell } from "./views";

// A server-rendered native form. One controller owns interaction in this subtree.
const initialMarkup = { __html: shell() };
export function Workspace() {
  const root = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (root.current) return connectWorkspace(root.current);
  }, []);
  return <div ref={root} dangerouslySetInnerHTML={initialMarkup} />;
}
