"use client";

import { useEffect, useState } from "react";

import { checkRobotJs, type RobotJsCheck } from "@/lib/robot-js";

/** Runs the Robot JS check once (may show the SDK's consent prompt); null while checking. */
export function useRobotJsCheck(): RobotJsCheck | null {
  const [check, setCheck] = useState<RobotJsCheck | null>(null);
  useEffect(() => {
    let live = true;
    void checkRobotJs().then((result) => {
      if (live) setCheck(result);
    });
    return () => {
      live = false;
    };
  }, []);
  return check;
}
