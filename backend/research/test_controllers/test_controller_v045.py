import unittest
from proposed_controller_v0_4_5 import validate_and_build, resolve

class V045Tests(unittest.TestCase):
 def build(self, utterances):
  events=[]; prior=set()
  for i,(line,candidate) in enumerate(utterances,1):
   events.extend(validate_and_build([candidate],line,prior,i))
  for i,e in enumerate(events): e["event_order"]=i
  return events
 def c(self,dim,val,evidence,scope="GLOBAL",target="",temporal="ACTIVE"):
  return {"candidate_id":"C","raw_dimension":dim,"value":val,"scope_kind":scope,
   "scope_target":target,"temporal_status":temporal,"evidence":evidence}
 def test_stable_concise_response_length(self):
  line="Please use concise answers in general."
  ev=self.build([(line,self.c("response_length","concise",line))])
  self.assertEqual(ev[0]["dimension"],"response_length")
  self.assertEqual(resolve(ev)["resolved_preferences"]["response_length"]["value"],"concise")
 def test_explicit_update_is_replacement(self):
  a="User: I prefer short explanations."
  b="User: From now on, give detailed explanations."
  ev=self.build([(a,self.c("detail_level","concise",a)),(b,self.c("detail_level","detailed",b))])
  self.assertEqual(ev[1]["operation"],"REPLACE")
  self.assertEqual(resolve(ev)["resolved_preferences"]["detail_level"]["value"],"detailed")
 def test_unmarked_conflict_requires_clarification(self):
  a="I prefer concise answers."
  b="Later: I prefer detailed answers."
  ev=self.build([(a,self.c("detail_level","concise",a)),(b,self.c("detail_level","detailed",b))])
  self.assertTrue(resolve(ev)["clarification_required"])
 def test_evidence_rejected_if_not_exact(self):
  line="Please use concise answers in general."
  ev=self.build([(line,self.c("response_length","concise","I prefer concise answers."))])
  self.assertEqual(ev,[])
 def test_temporary_override(self):
  a="I generally prefer concise answers."
  b="For this question, give a detailed answer."
  ev=self.build([(a,self.c("detail_level","concise",a)),
   (b,self.c("detail_level","detailed",b,"TURN","current_question"))])
  self.assertEqual(ev[1]["operation"],"TEMPORARY_OVERRIDE")
  self.assertEqual(resolve(ev)["resolved_preferences"]["detail_level"]["value"],"detailed")

if __name__=="__main__": unittest.main(verbosity=2)
