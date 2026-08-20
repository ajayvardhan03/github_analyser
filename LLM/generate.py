import logging
import time

from langchain.chat_models import ChatOpenAI
from langchain.prompts import PromptTemplate, ChatPromptTemplate
from langchain.docstore.document import Document
from langchain.text_splitter import CharacterTextSplitter
from langchain.chains import LLMChain, ReduceDocumentsChain, MapReduceDocumentsChain
from langchain.chains.combine_documents.stuff import StuffDocumentsChain

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("GenerateSummary")


class LLM_Summarize:
    """Perform all LLM operations"""

    def __init__(self, llm_token):
        self.llm = ChatOpenAI(model_name="gpt-4o-mini",temperature=0.1, openai_api_key=llm_token)
        self.code_summary_prompt = """You are an elite programmer who can understand Github Repository code give to you in text very
                                     well and summarize what is written in it.

                                    Code : {codes}

                                    Summarize the above list of codes present between delimiters in 50-70 words each and in paragraph.
                                    Store it in a list."""
        self.all_summary_prompt = """You are great at understanding bigger picture of a codebase by looking at summary of different code 
                                    files. Given the following summaries and you have to tell in detail what does the project do.
                                     
                                    Summaries : {summary_list}

                                    Limit final summary to 2000 words. Provide an elegant answer highlighting its purpose, 
                                    main features, and key technologies used. Include 2-3 emojis."""
        self.format_response = """
                                Given a below text modify it in HTML format for <p> tag. Use proper spacing, replace all space and line break with required
                                HTML tags. Highlight main words by using proper tags. Include headings if required.

                                Text : {text} 
                                """

    def summarize_repo(self, code_list):
        """
        Combine all different summaries from code files
        Generate a detailed summary of repo
        """

        code_list = [Document(page_content=code) for code in code_list]

        # Map
        MAP_PROMPT = PromptTemplate.from_template(template=self.code_summary_prompt)
        map_chain = LLMChain(llm=self.llm, prompt=MAP_PROMPT)

        # Reduce
        REDUCE_PROMPT = PromptTemplate.from_template(template=self.all_summary_prompt)
        reduce_chain = LLMChain(llm=self.llm, prompt=REDUCE_PROMPT)

        logger.info("Prompt Ready")

        combine_documents_chain = StuffDocumentsChain(
            llm_chain=reduce_chain, document_variable_name="summary_list"
        )
        reduce_documents_chain = ReduceDocumentsChain(
            combine_documents_chain=combine_documents_chain,
            collapse_documents_chain=combine_documents_chain,
            token_max=4000,
        )

        # This chain is assembled for its component parts (map_chain via
        # .llm_chain, reduce_chain via .reduce_documents_chain below) rather
        # than run as a whole — see the note above the manual loop for why.
        map_reduce_chain = MapReduceDocumentsChain(
            llm_chain=map_chain,
            reduce_documents_chain=reduce_documents_chain,
            document_variable_name="codes",
            return_intermediate_steps=False,
        )

        # Split text
        text_splitter = CharacterTextSplitter.from_tiktoken_encoder(
            chunk_size=1000, chunk_overlap=0
        )
        split_docs = text_splitter.split_documents(code_list)

        logger.info("Running LLM")
        # map_reduce_chain.run(split_docs) would fire the map step's LLM
        # calls back-to-back, which blows through OpenAI's free-tier rate
        # limit (3 requests/minute). Driving the map step by hand below lets
        # us pace each call and skip/retry a chunk that fails instead of
        # aborting the whole run.
        #result = map_reduce_chain.run(split_docs)

        logger.info("Running LLM (manual rate control)")

        results = []
        for i, doc in enumerate(split_docs):
            try:
                # run the "map" stage manually for each chunk
                partial = map_reduce_chain.llm_chain.run(codes=doc.page_content)
                results.append(partial)
                logger.info(f"Processed chunk {i+1}/{len(split_docs)}")
                time.sleep(20)  # wait 20 seconds before next API call (3 RPM limit)
            except Exception as e:
                logger.warning(f"Chunk {i+1} failed: {e}")
                time.sleep(25)  # back off a bit and continue
                continue

        # now reduce (combine) all partial summaries into one final summary,
        # again calling the reduce step's LLM chain directly rather than via
        # map_reduce_chain.run() for the same rate-limit reason as above.
        result = map_reduce_chain.reduce_documents_chain.combine_documents_chain.llm_chain.run(
            summary_list="\n".join(results)
        )


        # Change response from LLM to HTML format
        FORMAT_PROMPT = ChatPromptTemplate.from_template(self.format_response)
        FORMAT_MSG = FORMAT_PROMPT.format_messages(text=result)
        response = self.llm(FORMAT_MSG).content

        logger.info("Result Generated")

        return response
