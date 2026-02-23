from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import List, Optional
import anthropic
import httpx
import json
import os

app = FastAPI(title="SynBio-OS", description="AI-powered synthetic biology operating system for genetic circuit design")
client = anthropic.Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY", ""))

class GeneticCircuit(BaseModel):
  organism: str
  desired_function: str
  constraints: Optional[str] = None

class CircuitDesign(BaseModel):
  circuit_name: str
  organism: str
  genetic_parts: List[str]
  promoters: List[str]
  terminators: List[str]
  assembly_instructions: str
  safety_assessment: str
  estimated_efficiency: float

class ProteinQuery(BaseModel):
  protein_name: str
  organism: str
  function: str

class ProteinDesign(BaseModel):
  protein_name: str
  sequence_suggestion: str
  structure_prediction: str
  function_notes: str
  expression_vector: str

BIO_PARTS_DB = {
  "promoters": ["T7", "lac", "tac", "araBAD", "pTet", "pLac", "CMV", "EF1a"],
  "terminators": ["T1", "T7Te", "rrnB", "bghpA", "SV40"],
  "reporters": ["GFP", "mCherry", "luciferase", "lacZ", "HIS3"],
  "selection": ["AmpR", "KanR", "CamR", "HygR", "Puro"],
  "regulatory": ["LacI", "TetR", "AraC", "cI", "CRISPRi"],
}

async def search_addgene(query: str) -> List[dict]:
  async with httpx.AsyncClient() as hclient:
    try:
      url = "https://www.addgene.org/search/catalog/plasmids/"
      params = {"q": query, "page_size": 3}
      r = await hclient.get(url, params=params, timeout=10, headers={"Accept": "application/json"})
      return [{"source": "addgene", "query": query, "status": "searched"}]
    except:
      return [{"source": "addgene", "query": query, "status": "unavailable"}]

async def fetch_uniprot(protein: str) -> dict:
  async with httpx.AsyncClient() as hclient:
    try:
      url = f"https://rest.uniprot.org/uniprotkb/search"
      params = {"query": protein, "format": "json", "size": 1}
      r = await hclient.get(url, params=params, timeout=10)
      data = r.json()
      results = data.get("results", [])
      if results:
        entry = results[0]
        return {
          "accession": entry.get("primaryAccession", ""),
          "name": entry.get("uniProtkbId", protein),
          "function": entry.get("proteinDescription", {}).get("recommendedName", {}).get("fullName", {}).get("value", "unknown")
        }
      return {"name": protein, "function": "not found"}
    except:
      return {"name": protein, "function": "lookup failed"}

@app.post("/design-circuit", response_model=CircuitDesign)
async def design_genetic_circuit(circuit: GeneticCircuit):
  addgene_results = await search_addgene(circuit.desired_function)
  available_parts = BIO_PARTS_DB

  prompt = f"""You are a synthetic biology AI agent designing genetic circuits.

Organism: {circuit.organism}
Desired Function: {circuit.desired_function}
Constraints: {circuit.constraints or 'none specified'}
Available Parts: {available_parts}
Addgene Search: {addgene_results}

Design a genetic circuit and provide:
1. List of 3-5 genetic parts (genes, regulatory elements)
2. Best promoter(s) for expression
3. Appropriate terminator(s)
4. Step-by-step assembly instructions
5. Biosafety assessment (BSL level, containment needs)
6. Estimated circuit efficiency 0.0-1.0

Respond as JSON:
{{
  "circuit_name": "descriptive name",
  "genetic_parts": ["part1", "part2"],
  "promoters": ["promoter1"],
  "terminators": ["term1"],
  "assembly_instructions": "step by step",
  "safety_assessment": "BSL level and notes",
  "estimated_efficiency": 0.0
}}"""

  response = client.messages.create(
    model="claude-opus-4-5",
    max_tokens=1500,
    messages=[{"role": "user", "content": prompt}]
  )
  text = response.content[0].text
  start = text.find("{")
  end = text.rfind("}") + 1
  try:
    result = json.loads(text[start:end])
  except json.JSONDecodeError:
    result = {"circuit_name": "custom_circuit", "genetic_parts": [], "promoters": ["T7"], "terminators": ["T1"], "assembly_instructions": text, "safety_assessment": "BSL-1", "estimated_efficiency": 0.5}

  return CircuitDesign(
    circuit_name=result.get("circuit_name", "custom_circuit"),
    organism=circuit.organism,
    genetic_parts=result.get("genetic_parts", []),
    promoters=result.get("promoters", []),
    terminators=result.get("terminators", []),
    assembly_instructions=result.get("assembly_instructions", ""),
    safety_assessment=result.get("safety_assessment", ""),
    estimated_efficiency=result.get("estimated_efficiency", 0.5)
  )

@app.post("/design-protein", response_model=ProteinDesign)
async def design_protein(query: ProteinQuery):
  uniprot_data = await fetch_uniprot(query.protein_name)

  prompt = f"""You are a protein engineering AI agent.

Protein: {query.protein_name}
Organism: {query.organism}
Desired Function: {query.function}
UniProt Data: {uniprot_data}

Provide protein engineering suggestions as JSON:
{{"sequence_suggestion": "key domains/motifs to include", "structure_prediction": "predicted fold/class", "function_notes": "engineering notes", "expression_vector": "best expression system"}}"""

  response = client.messages.create(
    model="claude-opus-4-5",
    max_tokens=800,
    messages=[{"role": "user", "content": prompt}]
  )
  text = response.content[0].text
  start = text.find("{")
  end = text.rfind("}") + 1
  try:
    result = json.loads(text[start:end])
  except json.JSONDecodeError:
    result = {"sequence_suggestion": text, "structure_prediction": "alpha/beta", "function_notes": "", "expression_vector": "pET-28a"}

  return ProteinDesign(protein_name=query.protein_name, **result)

@app.get("/parts-database")
def get_parts():
  return BIO_PARTS_DB

@app.get("/health")
def health():
  return {"status": "ok", "service": "synbio-os"}

if __name__ == "__main__":
  import uvicorn
  uvicorn.run(app, host="0.0.0.0", port=8000)
