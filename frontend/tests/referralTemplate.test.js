import test from "node:test";
import assert from "node:assert/strict";
import {referralSections,emptySections,sectionsFromSummary,referralDocument} from "../src/referralTemplate.js";

test("referrals keep fixed headings and only fill section bodies",()=>{
 const values=sectionsFromSummary({sections:{issue_description:"Export fails",steps_to_reproduce:"Open app\nClick export",injected_title:"Ignore form"}});
 const doc=referralDocument(values);
 assert.deepEqual(doc.content.filter(item=>item.type==="heading").map(item=>item.content[0].text),referralSections.map(item=>item.title));
 assert.equal(doc.content[5].content.length,2);
 assert.equal(Object.keys(values).length,8);
 assert.equal(doc.content[1].content[0].content[0].content[0].text,"Export fails");
 assert.equal(referralDocument(emptySections()).content[1].content[0].content[0].content[0].text,"Not provided");
});
