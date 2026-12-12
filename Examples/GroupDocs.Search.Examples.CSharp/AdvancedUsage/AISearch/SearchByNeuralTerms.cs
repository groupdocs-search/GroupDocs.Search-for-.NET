using GroupDocs.Search.AI;
using GroupDocs.Search.Options;
using System;

namespace GroupDocs.Search.Examples.CSharp.AdvancedUsage.AISearch
{
    class SearchByNeuralTerms
    {
        public static void EncodingAndSearching()
        {
            string indexFolder = @"./AdvancedUsage/AISearch/SearchByNeuralTerms/EncodingAndSearching";
            string documentsFolder = Utils.BusinessDocumentsPath;
            string modelFolder = Utils.NeuralTermsModelPath;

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

            // Once: the model encodes the stored text of the documents
            index.AI.Runtime = new OnnxModelRuntime();
            index.AI.AddModel(ModelPackage.Load(modelFolder));
            index.AI.Encode();

            // Every search: neither the model nor the runtime is used
            RankedSearchResult result = index.AI.Search("how to end a rental agreement early");
            foreach (RankedDocument document in result)
            {
                Console.WriteLine(document.DocumentInfo.FilePath);
            }
        }

        public static void SearchingWithoutTheModel()
        {
            string indexFolder = @"./AdvancedUsage/AISearch/SearchByNeuralTerms/SearchingWithoutTheModel";
            string documentsFolder = Utils.BusinessDocumentsPath;
            string modelFolder = Utils.NeuralTermsModelPath;

            Utils.PrintHeaderFromPath(indexFolder);
            if (!Utils.AreModelsPrepared(modelFolder))
            {
                return;
            }

            // An application that indexes: creating an index and encoding its documents by the model
            IndexSettings settings = new IndexSettings();
            settings.TextStorageSettings = new TextStorageSettings(Compression.High);
            using (Index indexer = new Index(indexFolder, settings, true))
            {
                indexer.Add(documentsFolder);
                indexer.AI.Runtime = new OnnxModelRuntime();
                indexer.AI.AddModel(ModelPackage.Load(modelFolder));
                indexer.AI.Encode();
            }

            // An application that only searches: opening the encoded index
            // It needs neither the model package nor a runtime
            Index index = new Index(indexFolder);

            // The search by the text and by the neural terms
            RankedSearchResult result = index.AI.Search("how to end a rental agreement early");
            Console.WriteLine("Used channels: " + result.UsedChannels);
            foreach (RankedDocument document in result)
            {
                Console.WriteLine(document.DocumentInfo.FilePath);
            }
        }

        public static void WhyAPassageIsFound()
        {
            string indexFolder = @"./AdvancedUsage/AISearch/SearchByNeuralTerms/WhyAPassageIsFound";
            string documentsFolder = Utils.BusinessDocumentsPath;
            string modelFolder = Utils.NeuralTermsModelPath;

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

            // Encoding the documents by the neural terms model
            index.AI.Runtime = new OnnxModelRuntime();
            index.AI.AddModel(ModelPackage.Load(modelFolder));
            index.AI.Encode();

            // Searching by the neural terms only
            RankedSearchOptions options = new RankedSearchOptions();
            options.Channels = RankingChannels.NeuralTerms;
            RankedSearchResult result = index.AI.Search("how to end a rental agreement early", options);

            // Printing the tokens by which the best passage is found
            if (result.DocumentCount > 0 && result.GetFoundDocument(0).PassageCount > 0)
            {
                FoundPassage passage = result.GetFoundDocument(0).GetPassage(0);
                Console.WriteLine(passage.Text);
                for (int i = 0; i < passage.MatchedTokenCount; i++)
                {
                    MatchedToken token = passage.GetMatchedToken(i);
                    string origin = token.IsInText ? "in the text" : "added by the model";
                    Console.WriteLine(token.Token + "  " + token.Weight.ToString("F2") + "  " + origin);
                }
            }
        }
    }
}
