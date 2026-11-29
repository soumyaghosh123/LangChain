from langchain_deepseek import ChatDeepSeek

# Initialize the model (automatically reads DEEPSEEK_API_KEY from environment)
llm = ChatDeepSeek(
    model="deepseek-chat",  # Use "deepseek-reasoner" for R1 reasoning models
    temperature=0,
    max_tokens=None,
    timeout=None,
    max_retries=2,
)

messages = [
    ("system", "You are a helpful coding assistant."),
    ("human", "Write a Python function to reverse a string."),
]

response = llm.invoke(messages)
print(response.content)