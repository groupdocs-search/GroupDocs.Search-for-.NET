using GroupDocs.Search.AI;
using GroupDocs.Search.Options;
using System;
using System.Collections.Generic;

namespace GroupDocs.Search.Examples.CSharp.AdvancedUsage.AISearch
{
    class RerankingPassages
    {
        public static void NeuralReranker()
        {
            string indexFolder = @"./AdvancedUsage/AISearch/RerankingPassages/NeuralReranker";
            string documentsFolder = Utils.BusinessDocumentsPath;
            string modelFolder = Utils.RerankerModelPath;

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

            // The runtime runs the network of the reranker
            index.AI.Runtime = new OnnxModelRuntime();
            index.AI.AddModel(ModelPackage.Load(modelFolder));

            RankedSearchOptions options = new RankedSearchOptions();
            options.UseReranker = true;
            options.RerankedPassageCount = 20; // The reranker scores at most 20 passages
            options.TextPassageDocumentCount = 20; // The first 20 documents get passages from the text channel

            RankedSearchResult result = index.AI.Search("how to end a rental agreement early", options);
            PrintRerankedResult(result);
        }

        public static void SharedNeuralReranker()
        {
            string indexFolder = @"./AdvancedUsage/AISearch/RerankingPassages/SharedNeuralReranker";
            string documentsFolder = Utils.BusinessDocumentsPath;
            string modelFolder = Utils.RerankerModelPath;

            Utils.PrintHeaderFromPath(indexFolder);
            if (!Utils.AreModelsPrepared(modelFolder))
            {
                return;
            }

            // The index stores the text of its documents
            IndexSettings settings = new IndexSettings();
            settings.TextStorageSettings = new TextStorageSettings(Compression.High);

            // The reranker belongs to the application: the same object can be set to several indexes,
            // and it is disposed after the indexes are closed
            ModelPackage package = ModelPackage.Load(modelFolder);
            using (NeuralReranker reranker = new NeuralReranker(package, new OnnxModelRuntime()))
            using (Index index = new Index(indexFolder, settings, true))
            {
                // Indexing documents from the specified folder
                index.Add(documentsFolder);

                index.AI.Reranker = reranker;

                RankedSearchOptions options = new RankedSearchOptions();
                options.UseReranker = true;
                options.TextPassageDocumentCount = 10; // The documents are not encoded: the text channel gives the passages
                RankedSearchResult result = index.AI.Search("how to end a rental agreement early", options);
                PrintRerankedResult(result);
            }
        }

        public static void RerankerOfYourApplication()
        {
            string indexFolder = @"./AdvancedUsage/AISearch/RerankingPassages/RerankerOfYourApplication";
            string documentsFolder = Utils.BusinessDocumentsPath;

            Utils.PrintHeaderFromPath(indexFolder);

            // Creating an index that stores the text of the documents
            IndexSettings settings = new IndexSettings();
            settings.TextStorageSettings = new TextStorageSettings(Compression.High);
            Index index = new Index(indexFolder, settings, true);

            // Indexing documents from the specified folder
            index.Add(documentsFolder);

            // The reranker of the application scores the best passages
            index.AI.Reranker = new WordOverlapReranker();

            RankedSearchOptions options = new RankedSearchOptions();
            options.UseReranker = true;
            options.TextPassageDocumentCount = 10; // The documents are not encoded: the text channel gives the passages
            RankedSearchResult result = index.AI.Search("how to end a rental agreement early", options);
            PrintRerankedResult(result);
        }

        private static void PrintRerankedResult(RankedSearchResult result)
        {
            Console.WriteLine("Reranked: " + result.Reranked);
            foreach (RankedDocument document in result)
            {
                Console.WriteLine(document.DocumentInfo.FilePath);
                if (document.PassageCount > 0 && document.GetPassage(0).IsReranked)
                {
                    Console.WriteLine("    " + document.GetPassage(0).RerankerScore.ToString("F2"));
                }
            }
        }

        // A reranker of the application. A passage is scored by the share of the words of the query that it has.
        // In a real application, the Score method calls a model or a service
        public class WordOverlapReranker : IReranker
        {
            // The method can be called by several threads at the same time: this class has no state
            public float[] Score(string query, string[] passages)
            {
                HashSet<string> queryWords = GetWords(query);
                float[] scores = new float[passages.Length];
                for (int i = 0; i < passages.Length; i++)
                {
                    scores[i] = GetScore(queryWords, passages[i]);
                }
                return scores;
            }

            private static float GetScore(HashSet<string> queryWords, string passage)
            {
                if (queryWords.Count == 0)
                {
                    return 0;
                }

                HashSet<string> passageWords = GetWords(passage);
                int count = 0;
                foreach (string word in queryWords)
                {
                    if (passageWords.Contains(word))
                    {
                        count++;
                    }
                }
                return (float)count / queryWords.Count;
            }

            private static HashSet<string> GetWords(string text)
            {
                // The words of three or more letters or digits, in the lower case
                HashSet<string> words = new HashSet<string>();
                int wordStart = 0;
                for (int i = 0; i <= text.Length; i++)
                {
                    if (i == text.Length || !char.IsLetterOrDigit(text[i]))
                    {
                        if (i - wordStart >= 3)
                        {
                            words.Add(text.Substring(wordStart, i - wordStart).ToLowerInvariant());
                        }
                        wordStart = i + 1;
                    }
                }
                return words;
            }
        }
    }
}
