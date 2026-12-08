using GroupDocs.Search.AI;
using GroupDocs.Search.Common;
using GroupDocs.Search.Highlighters;
using GroupDocs.Search.Options;
using GroupDocs.Search.Results;
using System;

namespace GroupDocs.Search.Examples.CSharp.AdvancedUsage.AISearch
{
    class AnswersWithCitations
    {
        public static void AskingAQuestion()
        {
            string indexFolder = @"./AdvancedUsage/AISearch/AnswersWithCitations/AskingAQuestion";
            string documentsFolder = Utils.BusinessDocumentsPath;

            Utils.PrintHeaderFromPath(indexFolder);

            // Creating an index that stores the text of the documents
            IndexSettings settings = new IndexSettings();
            settings.TextStorageSettings = new TextStorageSettings(Compression.High);
            Index index = new Index(indexFolder, settings, true);

            // Indexing documents from the specified folder
            index.Add(documentsFolder);

            // Setting the language model of the index
            index.AI.LanguageModel = new ChatCompletionLanguageModel(
                Utils.LanguageModelAddress, Utils.LanguageModelName, Utils.LanguageModelApiKey);

            // Asking a question
            Answer answer = index.AI.Ask("What is the notice period for early termination of the lease?");

            if (answer.Status == AnswerStatus.Answered)
            {
                // Every statement of the text ends with the number of its citation in square brackets
                Console.WriteLine(answer.Text);

                // The verified citations are the first ones
                for (int i = 0; i < answer.VerifiedCitationCount; i++)
                {
                    AnswerCitation citation = answer.GetCitation(i);
                    Console.WriteLine("[" + (i + 1) + "] " + citation.DocumentInfo.FilePath);
                    Console.WriteLine("    \"" + citation.Quote + "\"");
                }
            }
            else
            {
                Console.WriteLine("No answer: " + answer.Status + " " + answer.FailureMessage);
            }
        }

        public static void ShowingACitationInItsDocument()
        {
            string indexFolder = @"./AdvancedUsage/AISearch/AnswersWithCitations/ShowingACitationInItsDocument";
            string documentsFolder = Utils.BusinessDocumentsPath;
            string outputFile = @"./AdvancedUsage/AISearch/AnswersWithCitations/Citation.html";

            Utils.PrintHeaderFromPath(indexFolder);

            // Creating an index that stores the text of the documents
            IndexSettings settings = new IndexSettings();
            settings.TextStorageSettings = new TextStorageSettings(Compression.High);
            Index index = new Index(indexFolder, settings, true);

            // Indexing documents from the specified folder
            index.Add(documentsFolder);

            index.AI.LanguageModel = new ChatCompletionLanguageModel(
                Utils.LanguageModelAddress, Utils.LanguageModelName, Utils.LanguageModelApiKey);

            Answer answer = index.AI.Ask("What is the notice period for early termination of the lease?");
            if (answer.VerifiedCitationCount > 0)
            {
                AnswerCitation citation = answer.GetCitation(0);
                Console.WriteLine(citation.Statement);

                // Searching for the quote of the citation
                SearchQuery query = citation.CreateQuery();
                SearchResult result = index.Search(query);

                // Highlighting the quote in the text of its document
                for (int i = 0; i < result.DocumentCount; i++)
                {
                    FoundDocument document = result.GetFoundDocument(i);
                    if (document.DocumentInfo.FilePath == citation.DocumentInfo.FilePath)
                    {
                        OutputAdapter adapter = new FileOutputAdapter(OutputFormat.Html, outputFile);
                        Highlighter highlighter = new DocumentHighlighter(adapter);
                        index.Highlight(document, highlighter);
                        Console.WriteLine("The quote is highlighted in " + Utils.GetFullPath(outputFile));
                        break;
                    }
                }
            }
            else
            {
                Console.WriteLine("No verified citation: " + answer.Status + " " + answer.FailureMessage);
            }
        }

        public static void AnsweringByPermittedDocuments()
        {
            string indexFolder = @"./AdvancedUsage/AISearch/AnswersWithCitations/AnsweringByPermittedDocuments";
            string documentsFolder = Utils.BusinessDocumentsPath;

            Utils.PrintHeaderFromPath(indexFolder);

            // Creating an index that stores the text of the documents
            IndexSettings settings = new IndexSettings();
            settings.TextStorageSettings = new TextStorageSettings(Compression.High);
            Index index = new Index(indexFolder, settings, true);

            // Marking the documents of the sales department by an attribute during indexing
            index.Events.FileIndexing += (sender, args) =>
            {
                if (args.DocumentFullPath.EndsWith("Price List and Discounts 2024.txt", StringComparison.OrdinalIgnoreCase) ||
                    args.DocumentFullPath.EndsWith("Quarterly Sales Report Q3 2023.txt", StringComparison.OrdinalIgnoreCase))
                {
                    args.Attributes = new string[] { "department:sales" };
                }
            };

            // Indexing documents from the specified folder
            index.Add(documentsFolder);

            index.AI.LanguageModel = new ChatCompletionLanguageModel(
                Utils.LanguageModelAddress, Utils.LanguageModelName, Utils.LanguageModelApiKey);

            AskOptions options = new AskOptions();

            // Only the documents with the attribute of the department of the user:
            // the passages of the other documents do not reach the language model
            options.SearchDocumentFilter = SearchDocumentFilter.CreateAttribute("department:sales");

            // The answer in the language of the user, whatever the language of the documents is
            options.AdditionalInstructions = "Answer in German.";

            Answer answer = index.AI.Ask("What discount do we give for an annual contract?", options);
            Console.WriteLine(answer.Status + ": " + answer.Text);
            for (int i = 0; i < answer.VerifiedCitationCount; i++)
            {
                Console.WriteLine("[" + (i + 1) + "] " + answer.GetCitation(i).DocumentInfo.FilePath);
            }
        }
    }
}
