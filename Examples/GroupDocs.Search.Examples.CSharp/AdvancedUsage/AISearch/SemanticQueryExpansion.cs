using GroupDocs.Search.AI;
using GroupDocs.Search.Events;
using GroupDocs.Search.Options;
using GroupDocs.Search.Results;
using System;

namespace GroupDocs.Search.Examples.CSharp.AdvancedUsage.AISearch
{
    class SemanticQueryExpansion
    {
        public static void EnablingTheExpansion()
        {
            string indexFolder = @"./AdvancedUsage/AISearch/SemanticQueryExpansion/EnablingTheExpansion";
            string documentsFolder = Utils.BusinessDocumentsPath;
            string modelFolder = Utils.WordVectorsModelPath;

            Utils.PrintHeaderFromPath(indexFolder);
            if (!Utils.AreModelsPrepared(modelFolder))
            {
                return;
            }

            // Creating an index in the specified folder
            Index index = new Index(indexFolder, true);

            // Indexing documents from the specified folder
            index.Add(documentsFolder);

            // Adding the word vectors model: no runtime is needed
            index.AI.AddModel(ModelPackage.Load(modelFolder));

            // Enabling the semantic expansion
            SearchOptions options = new SearchOptions();
            options.SemanticExpansion.Enabled = true;

            // In addition to the word "contract", the words close to it in meaning are found, for example "contracts"
            string query = "contract";
            SearchResult result = index.Search(query, options);

            // Printing the found words of the documents
            Utils.TraceResult(query, result);
            for (int i = 0; i < result.DocumentCount; i++)
            {
                FoundDocument document = result.GetFoundDocument(i);
                Console.WriteLine(document.DocumentInfo.FilePath);
                Console.WriteLine("    " + string.Join(", ", document.Terms));
            }
        }

        public static void ExpansionOptions()
        {
            string indexFolder = @"./AdvancedUsage/AISearch/SemanticQueryExpansion/ExpansionOptions";
            string documentsFolder = Utils.BusinessDocumentsPath;
            string modelFolder = Utils.WordVectorsModelPath;

            Utils.PrintHeaderFromPath(indexFolder);
            if (!Utils.AreModelsPrepared(modelFolder))
            {
                return;
            }

            // Creating an index in the specified folder
            Index index = new Index(indexFolder, true);

            // Indexing documents from the specified folder
            index.Add(documentsFolder);

            // Adding the word vectors model: the model is not kept in the index, so it is added after every opening
            index.AI.AddModel(ModelPackage.Load(modelFolder));

            // Subscribing to the event of the search phases
            index.Events.SearchPhaseCompleted += (sender, args) =>
            {
                if (args.SearchPhase == SearchPhase.SemanticExpansion)
                {
                    Console.WriteLine("Expansion: " + string.Join(", ", args.Words));
                }
            };

            SearchOptions options = new SearchOptions();
            options.SemanticExpansion.Enabled = true;
            options.SemanticExpansion.MinSimilarity = 0.8; // Only the closest words
            options.SemanticExpansion.MaxExpansionCount = 5;

            string query = "contract";
            SearchResult result = index.Search(query, options);

            Utils.TraceResult(query, result);
        }
    }
}
