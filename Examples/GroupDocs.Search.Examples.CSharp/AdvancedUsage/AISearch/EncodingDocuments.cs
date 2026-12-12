using GroupDocs.Search.AI;
using GroupDocs.Search.Common;
using GroupDocs.Search.Options;
using System;

namespace GroupDocs.Search.Examples.CSharp.AdvancedUsage.AISearch
{
    class EncodingDocuments
    {
        public static void EncodingByTwoModels()
        {
            string indexFolder = @"./AdvancedUsage/AISearch/EncodingDocuments/EncodingByTwoModels";
            string documentsFolder = Utils.BusinessDocumentsPath;
            string neuralTermsFolder = Utils.NeuralTermsModelPath;
            string wordVectorsFolder = Utils.WordVectorsModelPath;

            Utils.PrintHeaderFromPath(indexFolder);
            if (!Utils.AreModelsPrepared(neuralTermsFolder, wordVectorsFolder))
            {
                return;
            }

            // Creating an index that stores the text of the documents
            IndexSettings settings = new IndexSettings();
            settings.TextStorageSettings = new TextStorageSettings(Compression.High);
            Index index = new Index(indexFolder, settings, true);

            // Indexing documents from the specified folder
            index.Add(documentsFolder);

            // Setting the models: the neural terms model needs a runtime, the word vectors model does not
            index.AI.Runtime = new OnnxModelRuntime();
            index.AI.AddModel(ModelPackage.Load(neuralTermsFolder));
            index.AI.Embedder = new WordVectorEmbedder(ModelPackage.Load(wordVectorsFolder));

            // Encoding the documents that are not encoded yet
            index.AI.Encode();

            // The ranked search uses the channels that the index has data for
            RankedSearchResult result = index.AI.Search("how to end a rental agreement early");
            Console.WriteLine("Used channels: " + result.UsedChannels);
            foreach (RankedDocument document in result)
            {
                Console.WriteLine(document.Score.ToString("F4") + "  " + document.DocumentInfo.FilePath);
            }
        }

        public static void ProgressAndCancellation()
        {
            string indexFolder = @"./AdvancedUsage/AISearch/EncodingDocuments/ProgressAndCancellation";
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

            // Setting the model and its runtime
            index.AI.Runtime = new OnnxModelRuntime();
            index.AI.AddModel(ModelPackage.Load(modelFolder));

            // Subscribing to the events of the index
            index.Events.OperationProgressChanged += (sender, args) =>
            {
                Console.WriteLine(args.ProcessedDocuments + " of " + args.TotalDocuments + ": " + args.LastDocumentPath);
            };
            index.Events.ErrorOccurred += (sender, args) =>
            {
                Console.WriteLine(args.Message);
            };

            // Encoding with a limit of time
            using (Cancellation cancellation = new Cancellation())
            {
                cancellation.CancelAfter(2 * 60 * 60 * 1000); // Two hours, in milliseconds

                EncodingOptions options = new EncodingOptions();
                options.Threads = 2;
                options.Cancellation = cancellation;
                index.AI.Encode(options);
            }

            // The documents that are left wait for the next call
            AIIndexInfo info = index.AI.GetInfo();
            Console.WriteLine("Encoded: " + info.EncodedDocumentCount + ", waiting: " + info.PendingDocumentCount);
        }

        public static void ChangingTheModel()
        {
            string indexFolder = @"./AdvancedUsage/AISearch/EncodingDocuments/ChangingTheModel";
            string documentsFolder = Utils.BusinessDocumentsPath;
            string wordVectorsFolder = Utils.WordVectorsModelPath;
            string modelFolder = Utils.PassageVectorsModelPath;

            Utils.PrintHeaderFromPath(indexFolder);
            if (!Utils.AreModelsPrepared(wordVectorsFolder, modelFolder))
            {
                return;
            }

            // Creating an index that stores the text of the documents
            IndexSettings settings = new IndexSettings();
            settings.TextStorageSettings = new TextStorageSettings(Compression.High);
            Index index = new Index(indexFolder, settings, true);

            // Indexing documents from the specified folder
            index.Add(documentsFolder);

            // Encoding the documents by the word vectors model
            index.AI.Embedder = new WordVectorEmbedder(ModelPackage.Load(wordVectorsFolder));
            index.AI.Encode();
            Console.WriteLine("Model of vectors: " + index.AI.GetInfo().PassageVectorsModelId);

            // Removing the AI data: the documents and the usual search are not affected
            index.AI.RemoveData();

            // Encoding the documents by another model of vectors
            index.AI.Runtime = new OnnxModelRuntime();
            index.AI.AddModel(ModelPackage.Load(modelFolder));
            index.AI.Encode();
            Console.WriteLine("Model of vectors: " + index.AI.GetInfo().PassageVectorsModelId);
        }
    }
}
