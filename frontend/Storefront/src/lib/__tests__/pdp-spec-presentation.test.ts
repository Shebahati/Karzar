import { describe, expect, it } from "vitest";
import { buildPdpSpecPresentation } from "@/lib/pdp-spec-presentation";
import registry from "@/lib/pdp-spec-registry.json";
import type { ProductSpecifications } from "@/types/product";

function make(technical_specs: ProductSpecifications["technical_specs"] = [], dimensions: ProductSpecifications["dimensions"] = [], features: ProductSpecifications["features"] = {}): ProductSpecifications {
  return {technical_specs,dimensions,features};
}
describe("PDP audited projection", () => {
  it("covers the complete 171 observed section/key pairs", () => {
    expect(registry.entries.filter(e=>e.observed)).toHaveLength(171);
    expect(new Set(registry.entries.map(e=>e.section+":"+e.key)).size).toBe(registry.entries.length);
  });
  it("deduplicates equal aliases without changing raw input", () => {
    const input=make([{key:"battery",value:"CR2032"},{key:"battery_type",value:"CR2032"}]);
    const before=JSON.stringify(input);
    const {rows}=buildPdpSpecPresentation(input);
    expect(rows.map(r=>[r.label,r.value])).toEqual([["نوع باتری","CR2032"]]);
    expect(JSON.stringify(input)).toBe(before);
  });
  it("does not choose between conflicting aliases", () => {
    const result=buildPdpSpecPresentation(make([{key:"battery",value:"CR2032"},{key:"battery_type",value:"SR44"}]));
    expect(result.rows).toHaveLength(0);
    expect(result.issues.map(i=>i.reason)).toEqual(["conflict","conflict"]);
  });
  it("hides legacy zero placeholders but keeps valid zeros and verified negative facts", () => {
    const result=buildPdpSpecPresentation({...make([{key:"accuracy",value:"0"}],[{key:"L_mm",value:"0.0"},{key:"a_mm",value:"21"}],{waterproof:false,data_output:false}),pdp_verified_feature_keys:["data_output"]});
    expect(result.rows.map(r=>[r.label,r.value])).toEqual([["دقت","0"],["بعد a","21 میلی‌متر"],["خروجی انتقال داده","ندارد"]]);
    expect(result.issues.map(i=>i.reason)).toContain("unverified_negative");
  });
  it("never leaks raw keys, internal sources, malformed extracted values, or missing values", () => {
    const result=buildPdpSpecPresentation(make([{key:"unknown_key",value:"secret"},{key:"catalog_source",value:"internal"},{key:"graduation",value:"of blade: 1mm and"},{key:"battery",value:"None"}]));
    expect(result.rows).toHaveLength(0);
    expect(result.issues.map(i=>i.reason)).toContain("unmapped");
    expect(result.issues.map(i=>i.reason)).toContain("invalid_value");
  });
  it("preserves industrial codes and uses explicit units only", () => {
    const result=buildPdpSpecPresentation(make([{key:"standard",value:"DIN 862"},{key:"resolution",value:'0.01mm/0.0005"'},{key:"max_speed_rpm",value:"4800"}], [{key:"overall_length_mm",value:"236 mm"}]));
    expect(result.rows.map(r=>r.value)).toEqual(["0.01 میلی‌متر/0.0005 اینچ","DIN 862","4800 دور بر دقیقه","236 میلی‌متر"]);
  });
  it("translates reviewed materials and preserves standardized codes", () => {
    const {rows}=buildPdpSpecPresentation(make([{key:"material",value:"carbon steel"},{key:"standard",value:"ISO1502"}]));
    expect(rows.map(r=>r.value)).toEqual(["فولاد کربنی","ISO1502"]);
  });
  it("does not present a model list as a measured accuracy", () => {
    const result=buildPdpSpecPresentation(make([{key:"accuracy",value:"models: 9561-50B, 9561-70B"}]));
    expect(result.rows).toHaveLength(0);
    expect(result.issues[0]?.reason).toBe("source_review");
  });
  it("translates a reviewed free-text measurement without changing its numbers", () => {
    const {rows}=buildPdpSpecPresentation(make([{key:"accuracy",value:"0.1 pixel"}]));
    expect(rows[0]?.value).toBe("0.1 پیکسل");
  });

});

// Six independently reviewed INSIZE micrometer scalar assertions (V23/V24).
describe("exact reviewed scalar assertions", () => {
  const assertions: NonNullable<ProductSpecifications["pdp_verified_spec_values"]> = [
    {section:"dimensions",key:"d1",value:"6.5 mm"},
    {section:"dimensions",key:"d2",value:"10 mm"},
    {section:"dimensions",key:"A",value:"38 mm"},
    {section:"dimensions",key:"B",value:"24 mm"},
    {section:"technical_specs",key:"repeatability",value:"1 µm"},
    {section:"technical_specs",key:"منبع تغذیه",value:"باتری شارژی، 24 ساعت کار مداوم"},
  ];
  const input = (): ProductSpecifications => make(
    assertions.filter(a=>a.section==="technical_specs").map(({key,value})=>({key,value})),
    assertions.filter(a=>a.section==="dimensions").map(({key,value})=>({key,value})),
    {data_output:false},
  );
  it("hides unapproved values and preserves negative-feature policy", () => {
    const result=buildPdpSpecPresentation(input());
    expect(result.rows).toHaveLength(0);
    expect(result.issues.some(i=>i.reason==="unverified_negative")).toBe(true);
  });
  it("shows all six exact assertions with provenance without mutating input", () => {
    const spec={...input(),pdp_verified_spec_values:assertions};
    const before=JSON.stringify(spec);
    const result=buildPdpSpecPresentation(spec);
    expect(result.rows).toHaveLength(6);
    for(const a of assertions) {
      const row=result.rows.find(r=>r.section===a.section && r.key===a.key);
      expect(row?.sourcePairs).toContainEqual({key:a.key,value:a.value});
    }
    expect(JSON.stringify(spec)).toBe(before);
  });
  it("rejects stale values, wrong sections, and unrelated keys", () => {
    const spec=input();
    spec.technical_specs.push({key:"catalog_source",value:"private source"});
    spec.pdp_verified_spec_values=[
      ...assertions.map(a=>({...a,value:a.value+" stale"})),
      {section:"technical_specs",key:"d1",value:"6.5 mm"},
      {section:"technical_specs",key:"catalog_source",value:"private source"},
    ];
    expect(buildPdpSpecPresentation(spec).rows).toHaveLength(0);
  });
});

describe("Persian measurement units (#621)", () => {
  it.each([
    ["0–6 in", "0–6 اینچ"],
    ["1/4 inch", "1/4 اینچ"],
    ['0.01mm/0.0005"', "0.01 میلی‌متر/0.0005 اینچ"],
    ["۰٫۰۱ μm", "۰٫۰۱ میکرومتر"],
    ["1 µm", "1 میکرومتر"],
    ["90°", "90 درجه"],
    ["2 deg", "2 درجه"],
    ["25 mm/s", "25 میلی‌متر بر ثانیه"],
    ["10 N·m", "10 نیوتن‌متر"],
    ["5 mW", "5 میلی‌وات"],
    ["5 MW", "5 مگاوات"],
    ["50 kHz", "50 کیلوهرتز"],
    ["50 MHz", "50 مگاهرتز"],
    ["20 °C", "20 درجه سلسیوس"],
    ["2 mm/rev", "2 mm/rev"],
  ])("localizes %s without modifying provenance", (raw, expected) => {
    const input=make([{key:"range",value:raw}]);
    const before=JSON.stringify(input);
    const result=buildPdpSpecPresentation(input);
    expect(result.rows[0]?.value).toBe(expected);
    expect(result.rows[0]?.sourcePairs).toEqual([{key:"range",value:raw}]);
    expect(JSON.stringify(input)).toBe(before);
  });
  it("preserves industrial identifiers", () => {
    const input=make([{key:"standard",value:"DIN 862"},{key:"thread",value:"1/4-20 UNC"},{key:"battery_type",value:"CR2032"}]);
    const result=buildPdpSpecPresentation(input);
    expect(result.rows.map(r=>r.value)).toEqual(expect.arrayContaining(["DIN 862","1/4-20 UNC","CR2032"]));
  });
});
