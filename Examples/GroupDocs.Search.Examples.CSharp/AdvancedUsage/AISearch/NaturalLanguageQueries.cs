using GroupDocs.Search.AI;
using GroupDocs.Search.Options;
using GroupDocs.Search.Results;
using System;

namespace GroupDocs.Search.Examples.CSharp.AdvancedUsage.AISearch
{
    class NaturalLanguageQueries
    {
        public static void TranslatingAndRunningARequest()
        {
            string indexFolder = @"./AdvancedUsage/AISearch/NaturalLanguageQueries/TranslatingAndRunningARequest";
            string documentsFolder = Utils.BusinessDocumentsPath;

            Utils.PrintHeaderFromPath(indexFolder);

            // Creating an index in the specified folder
            Index index = new Index(indexFolder, true);

            // Indexing documents from the specified folder
            index.Add(documentsFolder);

            // Setting the language model of the index
            index.AI.LanguageModel = new ChatCompletionLanguageModel(
                Utils.LanguageModelAddress, Utils.LanguageModelName, Utils.LanguageModelApiKey);

            // Translating the request of a user
            QueryTranslation translation = index.AI.CreateQuery("lease agreements of 2020, only pdf");
            Console.WriteLine("Understood as: " + translation.Explanation);
            Console.WriteLine("Query: " + translation.QueryText);

            if (translation.Route == QueryRoute.Ranked)
            {
                // A question or a subject: the ranked search, limited by the exact conditions of the request
                RankedSearchOptions options = new RankedSearchOptions();
                options.Filter = translation.Query;
                options.SearchDocumentFilter = translation.DocumentFilter;
                RankedSearchResult result = index.AI.Search(translation.RankedText, options);

                Console.WriteLine("Documents: " + result.DocumentCount);
                foreach (RankedDocument document in result)
                {
                    Console.WriteLine("    " + document.DocumentInfo.FilePath);
                }
            }
            else
            {
                // An exact query or a regular expression: the usual search
                SearchOptions options = new SearchOptions();
                options.SearchDocumentFilter = translation.DocumentFilter;
                SearchResult result = index.Search(translation.Query, options);

                Console.WriteLine("Documents: " + result.DocumentCount);
                for (int i = 0; i < result.DocumentCount; i++)
                {
                    Console.WriteLine("    " + result.GetFoundDocument(i).DocumentInfo.FilePath);
                }
            }
        }

        public static void TranslationOptions()
        {
            string indexFolder = @"./AdvancedUsage/AISearch/NaturalLanguageQueries/TranslationOptions";
            string documentsFolder = Utils.BusinessDocumentsPath;

            Utils.PrintHeaderFromPath(indexFolder);

            // Creating an index in the specified folder
            Index index = new Index(indexFolder, true);

            // Marking the documents of the legal department by an attribute during indexing
            index.Events.FileIndexing += (sender, args) =>
            {
                if (args.DocumentFullPath.EndsWith("Office Lease Agreement.docx", StringComparison.OrdinalIgnoreCase) ||
                    args.DocumentFullPath.EndsWith("Software Services Agreement.txt", StringComparison.OrdinalIgnoreCase))
                {
                    args.Attributes = new string[] { "confidential" };
                }
            };

            // Indexing documents from the specified folder
            index.Add(documentsFolder);

            index.AI.LanguageModel = new ChatCompletionLanguageModel(
                Utils.LanguageModelAddress, Utils.LanguageModelName, Utils.LanguageModelApiKey);

            QueryTranslationOptions options = new QueryTranslationOptions();

            // The application explains what the attributes and the fields of its documents mean
            options.AdditionalInstructions =
                "The attribute 'confidential' marks the documents of the legal department. " +
                "The field 'author' has the name of the person who has written a document.";

            // The date that the model takes for today: "last year" is 2022 for this request
            options.CurrentDate = new DateTime(2023, 6, 1);

            QueryTranslation translation = index.AI.CreateQuery("confidential documents written by Smith last year", options);
            Console.WriteLine("Translated: " + translation.Succeeded);
            Console.WriteLine("Understood as: " + translation.Explanation);
            Console.WriteLine("Route: " + translation.Route);
            Console.WriteLine("Query: " + translation.QueryText);
        }
    }
}
