using GroupDocs.Search.AI;
using GroupDocs.Search.Common;
using GroupDocs.Search.Options;
using GroupDocs.Search.Results;
using System;

namespace GroupDocs.Search.Examples.CSharp.AdvancedUsage.AISearch
{
    class DocumentCategories
    {
        public static void SortingByTheIndexChannels()
        {
            string indexFolder = @"./AdvancedUsage/AISearch/DocumentCategories/SortingByTheIndexChannels";
            string documentsFolder = Utils.BusinessDocumentsPath;
            string modelFolder = Utils.WordVectorsModelPath;

            Utils.PrintHeaderFromPath(indexFolder);
            if (!Utils.AreModelsPrepared(modelFolder))
            {
                return;
            }

            // Creating an index that stores the text of the documents
            IndexSettings settings = new IndexSettings();
            settings.TextStorageSettings = new TextStorageSettings(Compression.High);
            Index index = new Index(indexFolder, settings, true);

            // Indexing documents from the specified folder
            index.Add(documentsFolder);

            // Encoding the documents by the model of vectors; the sorting uses the same model, as a search does
            index.AI.Embedder = new WordVectorEmbedder(ModelPackage.Load(modelFolder));
            index.AI.Encode();

            // Describing the categories: an attribute and a description in words
            EnrichmentOptions options = new EnrichmentOptions();
            options.AddCategory("type:contract", "Contracts: agreements between parties, obligations, terms, signatures");
            options.AddCategory("type:invoice", "Invoices: bills, amounts due, payment details");
            options.AddCategory("type:report", "Reports: results of a period, analysis, figures, conclusions");

            // Sorting the documents
            EnrichmentReport report = index.AI.Enrich(options);
            Console.WriteLine("Documents: " + report.DocumentCount);
            Console.WriteLine("Sorted: " + report.ClassifiedDocumentCount);
            Console.WriteLine("Not sorted, the decision is not confident: " + report.UnclassifiedDocumentCount);
            Console.WriteLine("Not examined, for example not encoded: " + report.PendingDocumentCount);
            for (int i = 0; i < report.CategoryCount; i++)
            {
                Console.WriteLine(report.GetCategory(i).Attribute + ": " + report.GetCategoryDocumentCount(i));
            }

            // Searching in the documents of a category
            SearchOptions searchOptions = new SearchOptions();
            searchOptions.SearchDocumentFilter = SearchDocumentFilter.CreateAttribute("type:contract");
            string query = "termination OR notice";
            SearchResult result = index.Search(query, searchOptions);

            Utils.TraceResult(query, result);
        }

        public static void SortingWithALanguageModel()
        {
            string indexFolder = @"./AdvancedUsage/AISearch/DocumentCategories/SortingWithALanguageModel";
            string documentsFolder = Utils.BusinessDocumentsPath;

            Utils.PrintHeaderFromPath(indexFolder);

            // Creating an index that stores the text of the documents
            IndexSettings settings = new IndexSettings();
            settings.TextStorageSettings = new TextStorageSettings(Compression.High);
            Index index = new Index(indexFolder, settings, true);

            // Indexing documents from the specified folder
            index.Add(documentsFolder);

            index.AI.LanguageModel = new ChatCompletionLanguageModel(
                Utils.LanguageModelAddress, Utils.LanguageModelName, Utils.LanguageModelApiKey);

            EnrichmentOptions options = new EnrichmentOptions();
            options.AddCategory("type:contract", "Contracts: agreements between parties, obligations, terms, signatures");
            options.AddCategory("type:invoice", "Invoices: bills, amounts due, payment details");
            options.UnclassifiedAttribute = "type:other"; // For the documents that belong to none of the categories
            options.UseIndexChannels = false; // The documents are not encoded: every document is given to the language model
            options.UseLanguageModel = true;
            options.MaxLanguageModelDocumentCount = 500; // At most 500 documents are given to the model by this call

            EnrichmentReport report = index.AI.Enrich(options);
            Console.WriteLine("Sorted: " + report.ClassifiedDocumentCount);
            Console.WriteLine("Belong to no category: " + report.UnclassifiedDocumentCount);
            Console.WriteLine("Read by the model: " + report.LanguageModelDocumentCount);
            Console.WriteLine("Requests to the model: " + report.LanguageModelRequestCount);

            // Printing the decisions on the documents
            foreach (EnrichedDocument document in report)
            {
                Console.WriteLine(document.FilePath + ": " + (document.Attribute ?? "no attribute") + ", " + document.Method);
            }
        }

        public static void ReviewingTheDecisions()
        {
            string indexFolder = @"./AdvancedUsage/AISearch/DocumentCategories/ReviewingTheDecisions";
            string documentsFolder = Utils.BusinessDocumentsPath;
            string modelFolder = Utils.WordVectorsModelPath;

            Utils.PrintHeaderFromPath(indexFolder);
            if (!Utils.AreModelsPrepared(modelFolder))
            {
                return;
            }

            // Creating an index that stores the text of the documents
            IndexSettings settings = new IndexSettings();
            settings.TextStorageSettings = new TextStorageSettings(Compression.High);
            Index index = new Index(indexFolder, settings, true);

            // Indexing documents from the specified folder
            index.Add(documentsFolder);

            // Encoding the documents by the model of vectors
            index.AI.Embedder = new WordVectorEmbedder(ModelPackage.Load(modelFolder));
            index.AI.Encode();

            EnrichmentOptions options = new EnrichmentOptions();
            options.AddCategory("type:contract", "Contracts: agreements between parties, obligations, terms, signatures");
            options.AddCategory("type:invoice", "Invoices: bills, amounts due, payment details");
            options.MinConfidence = 0.7;
            options.ApplyChanges = false; // Only the report: the attributes of the documents are not changed

            EnrichmentReport report = index.AI.Enrich(options);

            // Printing the decisions: the documents that would get an attribute
            foreach (EnrichedDocument document in report)
            {
                if (document.Attribute != null)
                {
                    string confidence = document.Confidence.ToString("F2");
                    Console.WriteLine(document.FilePath + ": " + document.Attribute + ", " + confidence + ", " + document.Method);
                }
            }

            // Applying the decisions after a review
            AttributeChangeBatch batch = report.CreateAttributeChanges();
            index.ChangeAttributes(batch);
        }
    }
}
