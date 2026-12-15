# ZenAssist – Enterprise Knowledge Assistant

## 1. Project Overview

ZenAssist is an AI-powered enterprise knowledge assistant developed for ZenCorp Industries.

It helps employees find answers to HR, IT and company policy-related questions using internal policy documents.

## 2. Problem Statement

ZenCorp's HR and IT helpdesks receive approximately 400 repetitive questions every week. Employees struggle to find information in existing policy documents.

ZenAssist aims to reduce repetitive helpdesk queries by providing accurate, source-backed answers.

## 3. Key Features

- Policy document ingestion
- Natural language question answering
- Retrieval-Augmented Generation (RAG)
- Source citations
- Policy owner lookup
- Helpdesk ticket creation with user confirmation
- Evaluation and security controls

## 4. Technology Stack

- Python
- FastAPI
- Claude API
- Pydantic
- Vector Database
- MCP
- Streamlit
- Docker
- GitHub Actions
- Microsoft Azure

## 5. Project Structure

- app/ – Application code
- data/ – Policy documents
- prompts/ – Prompt templates
- mcp_server/ – MCP tools
- eval/ – Evaluation scripts
- tests/ – Automated tests
- infra/ – Deployment configuration
- docs/ – Project documentation
