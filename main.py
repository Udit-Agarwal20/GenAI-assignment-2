import warnings

warnings.filterwarnings("ignore", category=DeprecationWarning)

import os
import re
import sys
import time
from dotenv import load_dotenv
from langchain_community.document_loaders import PyPDFLoader
from langchain_community.vectorstores import FAISS
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_experimental.text_splitter import SemanticChunker
from langchain_google_genai import ChatGoogleGenerativeAI, GoogleGenerativeAIEmbeddings

load_dotenv()

PDF_PATH = "rulebook.pdf"
EMBEDDING_MODEL = "gemini-embedding-001"
CHAT_MODEL = "gemini-3.5-flash-lite"
MAX_HISTORY_MESSAGES = 10


def clean_text(text: str) -> str:
    """Normalize whitespace and de-hyphenate line breaks from extracted PDF text."""
    text = re.sub(r"-\n(\w+)", r"\1", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()


def build_vectorstore(embeddings: GoogleGenerativeAIEmbeddings) -> FAISS:
    """Rebuild the legacy baseline in memory from a trusted local source."""
    if not os.path.isfile(PDF_PATH):
        raise FileNotFoundError(
            f"Source PDF '{PDF_PATH}' not found."
        )

    loader = PyPDFLoader(PDF_PATH)
    pages = loader.load()

    cleaned_pages = []
    for page in pages:
        page.page_content = clean_text(page.page_content)
        if page.page_content:
            cleaned_pages.append(page)

    splitter = SemanticChunker(
        embeddings=embeddings,
        breakpoint_threshold_type="percentile",
        breakpoint_threshold_amount=90,
    )

    chunks = []
    for i, page in enumerate(cleaned_pages):
        for attempt in range(3):
            try:
                page_chunks = splitter.split_documents([page])
                chunks.extend(page_chunks)
                print(
                    f"Chunked page {i + 1}/{len(cleaned_pages)} -> {len(page_chunks)} chunks"
                )
                break
            except Exception as e:
                if attempt < 2 and ("429" in str(e) or "RESOURCE_EXHAUSTED" in str(e)):
                    print(f"Rate limit hit on page {i + 1}. Waiting 35s...")
                    time.sleep(35)
                else:
                    raise

    if not chunks:
        raise ValueError(f"No readable text chunks could be extracted from '{PDF_PATH}'.")

    print("Building in-memory FAISS index…")
    return FAISS.from_documents(chunks, embeddings)


def build_prompt() -> ChatPromptTemplate:
    """Create the grounded RAG prompt with conversation history support."""
    return ChatPromptTemplate.from_messages([
        (
            "system",
            "You are an HR assistant for Harborline Supply Co. "
            "Answer the question using ONLY the provided context. "
            "If the answer isn't in the context, say you don't know.\n\n"
            "Context:\n{context}",
        ),
        MessagesPlaceholder("history"),
        ("human", "{question}"),
    ])


def run_chat() -> None:
    """Initialize the RAG pipeline and run the interactive CLI loop."""
    if not os.getenv("GOOGLE_API_KEY"):
        print(
            "Error: GOOGLE_API_KEY is not set. Add it to your .env file or environment.",
            file=sys.stderr,
        )
        sys.exit(1)

    embeddings = GoogleGenerativeAIEmbeddings(model=EMBEDDING_MODEL)
    vectorstore = build_vectorstore(embeddings)
    retriever = vectorstore.as_retriever(search_kwargs={"k": 4})
    llm = ChatGoogleGenerativeAI(model=CHAT_MODEL)
    prompt = build_prompt()
    history: list[tuple[str, str]] = []

    print(
        "\nRAG is ready! Ask a question about the Harborline Supply Co. rulebook "
        "(type 'exit' to quit)."
    )
    while True:
        try:
            question = input("\nYou: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye!")
            break

        if question.lower() in {"exit", "quit"}:
            break
        if not question:
            continue

        try:
            docs = retriever.invoke(question)
            context = "\n\n---\n\n".join(doc.page_content for doc in docs)
            messages = prompt.format_messages(
                context=context, history=history, question=question
            )
            response = llm.invoke(messages)
            answer = response.text
            print(f"\nBot: {answer}")
            history.extend([("human", question), ("ai", answer)])
            history = history[-MAX_HISTORY_MESSAGES:]
        except Exception as e:
            print(f"\nAPI error (try again in a moment): {e}")


if __name__ == "__main__":
    run_chat()
