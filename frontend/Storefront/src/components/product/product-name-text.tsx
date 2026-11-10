import { Fragment } from "react";

export function ProductNameText({
  name,
  code,
}: {
  name: string;
  code?: string | null;
}) {
  if (!code || !name.includes(code)) return name;

  const parts = name.split(code);

  return parts.map((part, index) => (
    <Fragment key={`${index}:${part}`}>
      {part}
      {index < parts.length - 1 ? <bdi dir="ltr">{code}</bdi> : null}
    </Fragment>
  ));
}
