import { describe, expect, it } from "vitest";

import { assertBuildEnv, missingBuildEnv } from "./build-env";

const FULL = { NEXT_PUBLIC_API_URL: "https://api.example.com", NEXT_PUBLIC_S3_URL: "https://s3.example.com" };

describe("build env", () => {
  it("accepts a build with both URLs", () => {
    expect(missingBuildEnv(FULL)).toEqual([]);
    expect(() => assertBuildEnv(FULL)).not.toThrow();
  });

  it("treats unset and blank values as missing", () => {
    expect(missingBuildEnv({})).toEqual(["NEXT_PUBLIC_API_URL", "NEXT_PUBLIC_S3_URL"]);
    expect(missingBuildEnv({ ...FULL, NEXT_PUBLIC_S3_URL: "  " })).toEqual(["NEXT_PUBLIC_S3_URL"]);
  });

  it("names every missing variable and where to set it", () => {
    expect(() => assertBuildEnv({})).toThrow(
      /NEXT_PUBLIC_API_URL, NEXT_PUBLIC_S3_URL are not set\. Set them in web\/\.env\.local/,
    );
    expect(() => assertBuildEnv({ NEXT_PUBLIC_S3_URL: "https://s3.example.com" })).toThrow(
      /NEXT_PUBLIC_API_URL is not set/,
    );
  });
});
