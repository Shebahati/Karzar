import { readFileSync, writeFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { buildPdpSpecPresentation } from "@/lib/pdp-spec-presentation";
import type { ProductSpecifications } from "@/types/product";

type AuditRow = {id:number;sku:string;brand_id:number|null;specifications:Record<string,unknown>};
const input=process.env.PDP_AUDIT_INPUT;
const output=process.env.PDP_AUDIT_OUTPUT;

function record(value:unknown):Record<string,unknown> {
  return value && typeof value==="object" && !Array.isArray(value) ? value as Record<string,unknown> : {};
}
function pairs(value:unknown):{key:string;value:string}[] {
  const raw=Array.isArray(value) ? value.map(item=>[record(item).key,record(item).value]) : Object.entries(record(value));
  return raw.flatMap(([key,value])=>typeof key==="string"&&value!=null?[{key,value:String(value)}]:[]);
}
describe("read-only PDP catalog snapshot audit",()=>{
  it.skipIf(!input||!output)("projects every captured product and records review issues",()=>{
    const products=JSON.parse(readFileSync(input!,"utf8")) as AuditRow[];
    expect(products.length).toBeGreaterThan(0);
    const summary={products:products.length,insize:0,with_rows:0,without_rows:0,insize_with_rows:0,with_issues:0};
    const topLevel=new Map<string,Record<string,number>>();
    const reviews=new Map<string,{count:number;examples:{id:number;sku:string}[]}>();
    const latinValues=new Map<string,{label:string;value:string;count:number;examples:{id:number;sku:string}[]}>();
    const insizeWithoutRows: {id:number;sku:string;technicalKeys:string[];dimensionKeys:string[];featureShape:string;reasons:string[]}[] = [];
    const legacyFeatureArrays: {id:number;sku:string;length:number;types:string[];samples:unknown[]}[] = [];
    for(const product of products){
      const raw=record(product.specifications);
      if(product.brand_id===3)summary.insize++;
      for(const [key,value] of Object.entries(raw)){
        const kind=value===null?"null":Array.isArray(value)?"array":typeof value;
        const types=topLevel.get(key)??{};types[kind]=(types[kind]??0)+1;topLevel.set(key,types);
      }
      if (Array.isArray(raw.features)) legacyFeatureArrays.push({
        id:product.id,sku:product.sku,length:raw.features.length,
        types:[...new Set(raw.features.map(item=>item===null?"null":Array.isArray(item)?"array":typeof item))],
        samples:raw.features.slice(0,3).map(item=>typeof item==="string"?item.slice(0,300):item && typeof item==="object"?Object.keys(item):item),
      });
      const specs={
        technical_specs:pairs(raw.technical_specs),
        dimensions:pairs(raw.dimensions),
        features:record(raw.features),
        pdp_verified_feature_keys:Array.isArray(raw.pdp_verified_feature_keys)?raw.pdp_verified_feature_keys:[],
      } as ProductSpecifications;
      const result=buildPdpSpecPresentation(specs);
      if(result.rows.length){summary.with_rows++;if(product.brand_id===3)summary.insize_with_rows++;}else summary.without_rows++;
      if(product.brand_id===3&&!result.rows.length) insizeWithoutRows.push({
        id:product.id,sku:product.sku,technicalKeys:specs.technical_specs.map(row=>row.key),
        dimensionKeys:specs.dimensions.map(row=>row.key),
        featureShape:Array.isArray(raw.features)?"array":typeof raw.features,
        reasons:[...new Set(result.issues.map(issue=>issue.reason))],
      });
      if(result.issues.length)summary.with_issues++;
      for(const issue of result.issues){
        const key=issue.section+":"+issue.key+":"+issue.reason;
        const item=reviews.get(key)??{count:0,examples:[]};item.count++;
        if(item.examples.length<5)item.examples.push({id:product.id,sku:product.sku});
        reviews.set(key,item);
      }
      for(const row of result.rows){
        expect(row.label).toMatch(/[\u0600-\u06ff]/);
        // Candidates, not automatic errors: codes and standards are intentionally preserved.
        if (/[A-Za-z]{3,}/.test(row.value)) {
          const key=row.section+":"+row.key+"\0"+row.value;
          const item=latinValues.get(key)??{label:row.label,value:row.value,count:0,examples:[]};
          item.count++; if(item.examples.length<5)item.examples.push({id:product.id,sku:product.sku});
          latinValues.set(key,item);
        }
      }
    }
    writeFileSync(output!,JSON.stringify({summary,top_level_keys:Object.fromEntries(topLevel),review_issues:Object.fromEntries(reviews),insize_without_rows:insizeWithoutRows,legacy_feature_arrays:legacyFeatureArrays,latin_value_review_candidates:[...latinValues.values()].sort((a,b)=>b.count-a.count)},null,2)+"\n");
    console.log("PDP_FULL_SNAPSHOT_AUDIT=PASS",JSON.stringify(summary));
  });
});
