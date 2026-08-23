from fastapi import FastAPI, Request
import uvicorn

app = FastAPI()

@app.post("/jobs")
async def echo(request: Request):
    body = await request.body()
    print("RECEIVED JSON:", body.decode('utf-8'))
    return {"job_id": "4ed6eef2-0af0-4d56-a9b7-8f877d1d0e32"}

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8001)
