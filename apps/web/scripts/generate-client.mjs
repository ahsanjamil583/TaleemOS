import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const WEB_ROOT = path.resolve(__dirname, "..");
const OPENAPI_PATH = path.resolve(WEB_ROOT, "..", "api", "openapi.json");
const GENERATED_DIR = path.resolve(WEB_ROOT, "src", "generated");
const SCHEMA_FILE = path.join(GENERATED_DIR, "schema.ts");
const CLIENT_FILE = path.join(GENERATED_DIR, "client.ts");

function resolveSchemaType(schema) {
  if (!schema) return "unknown";
  if (schema.$ref) {
    return schema.$ref.split("/").pop();
  }
  if (schema.const !== undefined) {
    return JSON.stringify(schema.const);
  }
  if (Array.isArray(schema.enum)) {
    return schema.enum.map((v) => JSON.stringify(v)).join(" | ");
  }
  if (Array.isArray(schema.anyOf)) {
    return schema.anyOf.map(resolveSchemaType).join(" | ");
  }
  if (Array.isArray(schema.oneOf)) {
    return schema.oneOf.map(resolveSchemaType).join(" | ");
  }
  switch (schema.type) {
    case "string":
      return "string";
    case "integer":
    case "number":
      return "number";
    case "boolean":
      return "boolean";
    case "null":
      return "null";
    case "array":
      return `Array<${resolveSchemaType(schema.items)}>`;
    case "object":
      if (schema.properties) {
        const required = new Set(schema.required ?? []);
        const entries = Object.entries(schema.properties)
          .sort(([a], [b]) => a.localeCompare(b))
          .map(([prop, propSchema]) => {
            const opt = required.has(prop) ? "" : "?";
            return `  ${prop}${opt}: ${resolveSchemaType(propSchema)};`;
          });
        return `{\n${entries.join("\n")}\n}`;
      }
      return "Record<string, unknown>";
    default:
      return "unknown";
  }
}

function renderSchemaTs(openapi) {
  const lines = [
    "/* eslint-disable */",
    "// This file is auto-generated from apps/api/openapi.json. Do not edit manually.",
    "",
  ];

  const schemas = openapi.components?.schemas ?? {};
  for (const name of Object.keys(schemas).sort()) {
    const def = schemas[name];
    if (def.type === "object" && def.properties) {
      const required = new Set(def.required ?? []);
      lines.push(`export interface ${name} {`);
      for (const prop of Object.keys(def.properties).sort()) {
        const opt = required.has(prop) ? "" : "?";
        lines.push(`  ${prop}${opt}: ${resolveSchemaType(def.properties[prop])};`);
      }
      lines.push("}");
      lines.push("");
    } else {
      lines.push(`export type ${name} = ${resolveSchemaType(def)};`);
      lines.push("");
    }
  }

  return lines.join("\n");
}

function extractOperationSchema(operation) {
  const responses = operation.responses ?? {};
  const success = responses["200"] ?? responses["201"];
  const jsonSchema = success?.content?.["application/json"]?.schema;
  return resolveSchemaType(jsonSchema);
}

function renderClientTs(openapi) {
  const schemaNames = Object.keys(openapi.components?.schemas ?? {}).sort();
  const lines = [
    "/* eslint-disable */",
    "// This file is auto-generated from apps/api/openapi.json. Do not edit manually.",
    "",
  ];

  if (schemaNames.length > 0) {
    lines.push(`import type { ${schemaNames.join(", ")} } from "./schema";`);
    lines.push("");
    lines.push(`export type { ${schemaNames.join(", ")} };`);
    lines.push("");
  }

  lines.push(
    "export interface ApiCallResult<T> {",
    "  httpStatus: number;",
    "  payload: T;",
    "}",
    "",
    "const DEFAULT_BASE_URL = \"\";",
    "",
    "async function requestJson<T>(",
    "  url: string,",
    "  init: RequestInit,",
    "  allowedErrorStatuses: number[] = []",
    "): Promise<ApiCallResult<T>> {",
    "  const response = await fetch(url, {",
    "    ...init,",
    "    headers: {",
    "      Accept: \"application/json\",",
    "      ...(init.headers ?? {}),",
    "    },",
    "  });",
    "  const payload = (await response.json()) as T;",
    "  if (!response.ok && !allowedErrorStatuses.includes(response.status)) {",
    "    throw new Error(`Unexpected API status: ${response.status}`);",
    "  }",
    "  return { httpStatus: response.status, payload };",
    "}",
    ""
  );

  const paths = openapi.paths ?? {};
  for (const routePath of Object.keys(paths).sort()) {
    const methods = paths[routePath];
    for (const method of Object.keys(methods).sort()) {
      const op = methods[method];
      const opId = op.operationId;
      if (!opId) continue;
      const returnType = extractOperationSchema(op);
      const errorCodes = Object.keys(op.responses ?? {})
        .map((c) => Number(c))
        .filter((c) => Number.isInteger(c) && c >= 400);
      const allowedArg = errorCodes.length > 0 ? `[${errorCodes.join(", ")}]` : "[]";

      lines.push(
        `export async function ${opId}(baseUrl = DEFAULT_BASE_URL): Promise<ApiCallResult<${returnType}>> {`,
        `  return requestJson<${returnType}>(\`\${baseUrl}${routePath}\`, { method: "${method.toUpperCase()}" }, ${allowedArg});`,
        "}",
        ""
      );
    }
  }

  return lines.join("\n");
}

function main() {
  const isCheck = process.argv.includes("--check");
  if (!fs.existsSync(OPENAPI_PATH)) {
    console.error(`Missing OpenAPI snapshot at ${OPENAPI_PATH}`);
    process.exit(1);
  }

  const openapi = JSON.parse(fs.readFileSync(OPENAPI_PATH, "utf-8"));
  const expectedFiles = [
    { path: SCHEMA_FILE, content: renderSchemaTs(openapi) },
    { path: CLIENT_FILE, content: renderClientTs(openapi) },
  ];

  if (isCheck) {
    let hasDrift = false;
    for (const file of expectedFiles) {
      if (!fs.existsSync(file.path)) {
        console.error(`Generated file missing: ${path.relative(WEB_ROOT, file.path)}`);
        hasDrift = true;
        continue;
      }
      const actual = fs.readFileSync(file.path, "utf-8");
      if (actual !== file.content) {
        console.error(
          `Generated client drift detected in ${path.relative(WEB_ROOT, file.path)}. Run \`npm run client:generate\`.`
        );
        hasDrift = true;
      }
    }
    if (hasDrift) {
      process.exit(1);
    }
    console.log("Generated TypeScript client is up to date with OpenAPI snapshot.");
    return;
  }

  fs.mkdirSync(GENERATED_DIR, { recursive: true });
  for (const file of expectedFiles) {
    fs.writeFileSync(file.path, file.content, "utf-8");
    console.log(`Generated ${path.relative(WEB_ROOT, file.path)}`);
  }
}

main();
