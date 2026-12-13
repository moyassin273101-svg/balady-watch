import { defineConfig } from "@hey-api/openapi-ts";

// Zod schemas of the API contract, generated next to the types of `gen:api`.
// Only the zod plugin: no client, no SDK. Regenerate with `pnpm run gen:zod`.
export default defineConfig({
  input: "../openapi.json",
  output: { path: "src/schemas/generated", clean: true },
  plugins: [
    {
      name: "zod",
      requests: true,
      responses: true,
      definitions: true,
      // The API sends UTC datetimes without an offset today and with one later (lib/datetime.ts).
      dates: { local: true, offset: true },
    },
  ],
});
