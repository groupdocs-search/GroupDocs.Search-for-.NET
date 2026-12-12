using GroupDocs.Search.AI;
using GroupDocs.Search.Options;
using System;

namespace GroupDocs.Search.Examples.CSharp.AdvancedUsage.AISearch
{
    class ModelsForAISearch
    {
        public static void LoadingAModelPackage()
        {
            string modelFolder = Utils.WordVectorsModelPath;

            Utils.PrintHeaderFromPath(@"./AdvancedUsage/AISearch/ModelsForAISearch/LoadingAModelPackage");
            if (!Utils.AreModelsPrepared(modelFolder))
            {
                return;
            }

            // Reading the description of the model; the sizes of the files are checked
            ModelPackage package = ModelPackage.Load(modelFolder);
            Console.WriteLine(package.Id + " " + package.Version + ", " + package.Role + ", " + package.License);

            // Checking the files of the model by their checksums
            package.Verify();
            Console.WriteLine("The files of the model are verified");
        }

        public static void ConfiguringTheOnnxRuntime()
        {
            string indexFolder = @"./AdvancedUsage/AISearch/ModelsForAISearch/ConfiguringTheOnnxRuntime";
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

            // The runtime of the file OnnxModelRuntime.cs of these examples: the implementation of IModelRuntime
            // by ONNX Runtime, which computes on the processor by default
            OnnxModelRuntime runtime = new OnnxModelRuntime();
            runtime.ThreadCount = 4; // The number of the threads of a network; 0 means all the cores

            // To compute on the first video card through CUDA instead; the project references the package
            // Microsoft.ML.OnnxRuntime.Gpu then instead of Microsoft.ML.OnnxRuntime, and excludes the native library
            // of the processor if another package brings it (ExcludeAssets="all"):
            // runtime.ExecutionProvider = OnnxExecutionProvider.Cuda;
            // runtime.DeviceId = 0;

            index.AI.Runtime = runtime;
            index.AI.AddModel(ModelPackage.Load(modelFolder));
            index.AI.Encode();

            AIIndexInfo info = index.AI.GetInfo();
            Console.WriteLine("Encoded documents: " + info.EncodedDocumentCount + ", passages: " + info.PassageCount);
        }
    }
}
