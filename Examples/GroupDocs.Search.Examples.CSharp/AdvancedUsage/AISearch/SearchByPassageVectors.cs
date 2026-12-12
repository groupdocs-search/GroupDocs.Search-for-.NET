using GroupDocs.Search.AI;
using GroupDocs.Search.Options;
using System;

namespace GroupDocs.Search.Examples.CSharp.AdvancedUsage.AISearch
{
    class SearchByPassageVectors
    {
        public static void WordVectorsModel()
        {
            string indexFolder = @"./AdvancedUsage/AISearch/SearchByPassageVectors/WordVectorsModel";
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

            // The model encodes the passages of the documents; no runtime is needed
            index.AI.Embedder = new WordVectorEmbedder(ModelPackage.Load(modelFolder));
            index.AI.Encode();

            // A query in Russian finds the documents about the early termination of a lease in other languages too
            RankedSearchResult result = index.AI.Search("досрочное расторжение договора аренды");
            Console.WriteLine("Used channels: " + result.UsedChannels);
            foreach (RankedDocument document in result)
            {
                Console.WriteLine(document.DocumentInfo.FilePath);
            }
        }

        public static void OpeningAnEncodedIndex()
        {
            string indexFolder = @"./AdvancedUsage/AISearch/SearchByPassageVectors/OpeningAnEncodedIndex";
            string documentsFolder = Utils.BusinessDocumentsPath;
            string modelFolder = Utils.WordVectorsModelPath;

            Utils.PrintHeaderFromPath(indexFolder);
            if (!Utils.AreModelsPrepared(modelFolder))
            {
                return;
            }

            // Creating an index and encoding its documents by the word vectors model
            IndexSettings settings = new IndexSettings();
            settings.TextStorageSettings = new TextStorageSettings(Compression.High);
            using (Index indexer = new Index(indexFolder, settings, true))
            {
                indexer.Add(documentsFolder);
                indexer.AI.Embedder = new WordVectorEmbedder(ModelPackage.Load(modelFolder));
                indexer.AI.Encode();
            }

            // Opening the encoded index: the index keeps the identifier of its model of vectors
            // and the number of the components of a vector, but not the model itself
            Index index = new Index(indexFolder);

            // Without the model, a search passes over the passage vectors channel
            RankedSearchResult result1 = index.AI.Search("how to end a rental agreement early");
            Console.WriteLine("Used channels without the model: " + result1.UsedChannels);

            // The model converts the queries into vectors
            index.AI.Embedder = new WordVectorEmbedder(ModelPackage.Load(modelFolder));
            RankedSearchResult result2 = index.AI.Search("how to end a rental agreement early");
            Console.WriteLine("Used channels with the model: " + result2.UsedChannels);
        }

        public static void NeuralModelOfVectors()
        {
            string indexFolder = @"./AdvancedUsage/AISearch/SearchByPassageVectors/NeuralModelOfVectors";
            string documentsFolder = Utils.BusinessDocumentsPath;
            string modelFolder = Utils.PassageVectorsModelPath;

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

            // The runtime runs the network of the model
            index.AI.Runtime = new OnnxModelRuntime();
            index.AI.AddModel(ModelPackage.Load(modelFolder));

            // Encoding the documents and searching
            index.AI.Encode();
            RankedSearchResult result = index.AI.Search("how to end a rental agreement early");
            foreach (RankedDocument document in result)
            {
                Console.WriteLine(document.Score.ToString("F4") + "  " + document.DocumentInfo.FilePath);
            }
        }

        public static void OneModelForSeveralIndexes()
        {
            string contractsFolder = @"./AdvancedUsage/AISearch/SearchByPassageVectors/OneModelForSeveralIndexes/Contracts";
            string lettersFolder = @"./AdvancedUsage/AISearch/SearchByPassageVectors/OneModelForSeveralIndexes/Letters";
            string documentsFolder = Utils.BusinessDocumentsPath;
            string modelFolder = Utils.PassageVectorsModelPath;
            string query = "early termination by the tenant";

            Utils.PrintHeaderFromPath(@"./AdvancedUsage/AISearch/SearchByPassageVectors/OneModelForSeveralIndexes");
            if (!Utils.AreModelsPrepared(modelFolder))
            {
                return;
            }

            // The indexes store the text of their documents
            IndexSettings settings = new IndexSettings();
            settings.TextStorageSettings = new TextStorageSettings(Compression.High);

            // One model object serves both indexes; it is disposed after the indexes are closed
            ModelPackage package = ModelPackage.Load(modelFolder);
            using (NeuralTextEmbedder embedder = new NeuralTextEmbedder(package, new OnnxModelRuntime()))
            {
                using (Index contracts = new Index(contractsFolder, settings, true))
                using (Index letters = new Index(lettersFolder, settings, true))
                {
                    // Indexing the contracts and the letters into different indexes
                    contracts.Add(new string[]
                    {
                        documentsFolder + "Residential Lease Agreement 2020.pdf",
                        documentsFolder + "Office Lease Agreement.docx",
                        documentsFolder + "Software Services Agreement.txt",
                    });
                    letters.Add(documentsFolder + "Notice of Early Termination of Lease.txt");

                    // The network of the model is loaded once, when it is first needed
                    contracts.AI.Embedder = embedder;
                    letters.AI.Embedder = embedder;

                    // Encoding the documents of both indexes and searching
                    contracts.AI.Encode();
                    letters.AI.Encode();

                    RankedSearchResult result1 = contracts.AI.Search(query);
                    RankedSearchResult result2 = letters.AI.Search(query);

                    Console.WriteLine("Contracts:");
                    foreach (RankedDocument document in result1)
                    {
                        Console.WriteLine("    " + document.DocumentInfo.FilePath);
                    }
                    Console.WriteLine("Letters:");
                    foreach (RankedDocument document in result2)
                    {
                        Console.WriteLine("    " + document.DocumentInfo.FilePath);
                    }
                }
            }
        }

        public static void ModelOfYourApplication()
        {
            string indexFolder = @"./AdvancedUsage/AISearch/SearchByPassageVectors/ModelOfYourApplication";
            string documentsFolder = Utils.BusinessDocumentsPath;

            Utils.PrintHeaderFromPath(indexFolder);

            // Creating an index that stores the text of the documents
            IndexSettings settings = new IndexSettings();
            settings.TextStorageSettings = new TextStorageSettings(Compression.High);
            Index index = new Index(indexFolder, settings, true);

            // Indexing documents from the specified folder
            index.Add(documentsFolder);

            // The model of the application encodes the passages of the documents and the queries
            index.AI.Embedder = new CharacterTrigramEmbedder();
            index.AI.Encode();

            RankedSearchResult result = index.AI.Search("how to end a rental agreement early");
            Console.WriteLine("Used channels: " + result.UsedChannels);
            foreach (RankedDocument document in result)
            {
                Console.WriteLine(document.Score.ToString("F4") + "  " + document.DocumentInfo.FilePath);
            }
        }

        // A model of vectors of the application. A component of a vector counts the trigrams of the characters
        // of the words of a text that fall into it, so the texts that have similar words get vectors of close directions.
        // In a real application, the Embed method calls a model or a service
        public class CharacterTrigramEmbedder : ITextEmbedder
        {
            private const int VectorDimension = 1024;

            // The index remembers the identifier and the number of the components,
            // and accepts only this model afterwards
            public string ModelId
            {
                get { return "character-trigrams:1"; }
            }

            public int Dimension
            {
                get { return VectorDimension; }
            }

            // The members can be called by several threads at the same time: this class has no state
            public float[][] Embed(string[] texts, EmbeddingPurpose purpose)
            {
                // This model converts the queries and the passages of the documents in the same way.
                // Many models convert them differently, so the purpose of the texts is given
                float[][] vectors = new float[texts.Length][];
                for (int i = 0; i < texts.Length; i++)
                {
                    vectors[i] = GetVector(texts[i]);
                }
                return vectors;
            }

            private static float[] GetVector(string text)
            {
                float[] vector = new float[VectorDimension];
                string lowerText = text.ToLowerInvariant();
                int wordStart = 0;
                for (int i = 0; i <= lowerText.Length; i++)
                {
                    if (i == lowerText.Length || !char.IsLetterOrDigit(lowerText[i]))
                    {
                        if (i > wordStart)
                        {
                            // The marks of the start and of the end of a word give trigrams to its edges and to the short words
                            AddTrigrams(vector, "<" + lowerText.Substring(wordStart, i - wordStart) + ">");
                        }
                        wordStart = i + 1;
                    }
                }

                // A text without words gets a vector of a fixed direction: a vector must not be zero
                if (Array.TrueForAll(vector, component => component == 0))
                {
                    vector[0] = 1;
                }
                return vector;
            }

            private static void AddTrigrams(float[] vector, string word)
            {
                for (int i = 0; i + 3 <= word.Length; i++)
                {
                    // The FNV-1a hash of a trigram chooses its component of the vector
                    uint hash = 2166136261u;
                    for (int j = i; j < i + 3; j++)
                    {
                        hash = (hash ^ word[j]) * 16777619u;
                    }
                    vector[hash % VectorDimension] += 1;
                }
            }
        }
    }
}
