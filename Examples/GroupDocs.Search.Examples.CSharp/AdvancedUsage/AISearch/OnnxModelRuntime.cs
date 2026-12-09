namespace GroupDocs.Search.Examples.CSharp.AdvancedUsage.AISearch
{
    // The directives are inside the namespace: so the types of System and of ONNX Runtime are found before the
    // types of the namespaces that enclose the one that the file is copied to
    using GroupDocs.Search.AI;
    using Microsoft.ML.OnnxRuntime;
    using Microsoft.ML.OnnxRuntime.Tensors;
    using System;
    using System.Collections.Generic;
    using System.Globalization;
    using System.IO;

    /// <summary>
    /// Specifies the device that ONNX Runtime computes a model on.
    /// </summary>
    /// <remarks>
    /// Every value needs a native library of ONNX Runtime that supports it: the package Microsoft.ML.OnnxRuntime
    /// for a processor, Microsoft.ML.OnnxRuntime.Gpu for CUDA, Microsoft.ML.OnnxRuntime.DirectML for DirectML.
    /// Another execution provider of ONNX Runtime is set by <see cref="OnnxModelRuntime.ConfigureSession"/>.
    /// </remarks>
    public enum OnnxExecutionProvider
    {
        /// <summary>
        /// The processor. Any package with the native library of ONNX Runtime supports it.
        /// </summary>
        Cpu = 0,

        /// <summary>
        /// A video card of NVIDIA through CUDA. The package Microsoft.ML.OnnxRuntime.Gpu and the libraries of CUDA
        /// and cuDNN are required.
        /// </summary>
        Cuda = 1,

        /// <summary>
        /// A video card of any vendor through DirectML on Windows. The package Microsoft.ML.OnnxRuntime.DirectML is
        /// required.
        /// </summary>
        DirectML = 2,
    }

    /// <summary>
    /// Runs the neural networks of the models of GroupDocs.Search by ONNX Runtime: a ready implementation of
    /// <see cref="IModelRuntime"/> that an application copies into its project.
    /// </summary>
    /// <remarks>
    /// <para>
    /// The file needs the package of ONNX Runtime for the device, version 1.22.1 or later:
    /// Microsoft.ML.OnnxRuntime for a processor, Microsoft.ML.OnnxRuntime.Gpu for CUDA or
    /// Microsoft.ML.OnnxRuntime.DirectML for DirectML. The package of a video card has its own native library with
    /// the file name of the library of the processor, so if another package of the application brings the library
    /// of the processor, it is excluded by a reference to Microsoft.ML.OnnxRuntime with ExcludeAssets="all".
    /// </para>
    /// <para>
    /// GroupDocs.Search divides the texts into tokens, forms the batches and processes the output of a network;
    /// the runtime only computes. The properties are read when a network is opened: a change does not affect the
    /// sessions that are open. An instance can open several networks, also from several threads.
    /// </para>
    /// </remarks>
    public sealed class OnnxModelRuntime : IModelRuntime
    {
        /// <summary>The number of the tokens of a batch on a video card by default.</summary>
        private const int DefaultDeviceBatchTokenCount = 4096;

        private const string OnnxFormat = "onnx";

        private OnnxExecutionProvider executionProvider = OnnxExecutionProvider.Cpu;
        private int deviceId;
        private int threadCount;
        private int batchTokenCount;
        private Action<SessionOptions> configureSession;

        /// <summary>
        /// Initializes a new instance of the <see cref="OnnxModelRuntime"/> class that computes on the processor.
        /// </summary>
        public OnnxModelRuntime()
        {
        }

        /// <summary>
        /// Gets or sets the device that a model is computed on.
        /// The default value is <see cref="OnnxExecutionProvider.Cpu"/>.
        /// </summary>
        /// <value>The device that a model is computed on.</value>
        /// <exception cref="System.ArgumentOutOfRangeException">
        /// The value is not a member of <see cref="OnnxExecutionProvider"/>.
        /// </exception>
        public OnnxExecutionProvider ExecutionProvider
        {
            get { return executionProvider; }
            set
            {
                if (value != OnnxExecutionProvider.Cpu
                    && value != OnnxExecutionProvider.Cuda
                    && value != OnnxExecutionProvider.DirectML)
                {
                    throw new ArgumentOutOfRangeException(nameof(value));
                }

                executionProvider = value;
            }
        }

        /// <summary>
        /// Gets or sets the number of the video card for <see cref="OnnxExecutionProvider.Cuda"/> and
        /// <see cref="OnnxExecutionProvider.DirectML"/>. The default value is 0, the first video card.
        /// </summary>
        /// <value>The number of the video card.</value>
        /// <exception cref="System.ArgumentOutOfRangeException">The value is negative.</exception>
        public int DeviceId
        {
            get { return deviceId; }
            set
            {
                if (value < 0)
                {
                    throw new ArgumentOutOfRangeException(nameof(value), "The number of a device is not negative.");
                }

                deviceId = value;
            }
        }

        /// <summary>
        /// Gets or sets the number of the threads that compute a model on the processor.
        /// The default value is 0: ONNX Runtime uses all the cores of the processor.
        /// </summary>
        /// <value>The number of the threads, or 0 for the choice of ONNX Runtime.</value>
        /// <exception cref="System.ArgumentOutOfRangeException">The value is negative.</exception>
        public int ThreadCount
        {
            get { return threadCount; }
            set
            {
                if (value < 0)
                {
                    throw new ArgumentOutOfRangeException(nameof(value), "The number of threads is not negative.");
                }

                threadCount = value;
            }
        }

        /// <summary>
        /// Gets or sets the greatest number of the tokens, with the padding, of a batch that a network computes in
        /// one run. The default value is 0: the number is chosen by the device.
        /// </summary>
        /// <value>The greatest number of the tokens of a batch, or 0 for the choice by the device.</value>
        /// <remarks>
        /// <para>
        /// A session gives the number to GroupDocs.Search by <see cref="IModelSession.MaxBatchTokenCount"/>, and
        /// GroupDocs.Search forms the batches by it. With the value 0, a processor gets every sequence alone, and
        /// a video card gets sequences together within 4096 tokens.
        /// </para>
        /// <para>
        /// On a processor several sequences in a run are not computed faster than one by one, they take more
        /// memory, and a network with 8-bit weights gives a sequence slightly different numbers depending on the
        /// other sequences of the run. On a video card a greater value is faster and takes more memory of the
        /// card: a network of neural terms computes a number for every token of a run and every token of its
        /// vocabulary.
        /// </para>
        /// </remarks>
        /// <exception cref="System.ArgumentOutOfRangeException">The value is negative.</exception>
        public int BatchTokenCount
        {
            get { return batchTokenCount; }
            set
            {
                if (value < 0)
                {
                    throw new ArgumentOutOfRangeException(nameof(value), "The number of tokens is not negative.");
                }

                batchTokenCount = value;
            }
        }

        /// <summary>
        /// Gets or sets the method that changes the options of a session of ONNX Runtime before a network is
        /// loaded. The default value is <c>null</c>.
        /// </summary>
        /// <value>The method that changes the options of a session.</value>
        /// <remarks>
        /// The method is called after the other properties are applied. It can add an execution provider that
        /// <see cref="OnnxExecutionProvider"/> does not have, or change any other option.
        /// </remarks>
        public Action<SessionOptions> ConfigureSession
        {
            get { return configureSession; }
            set { configureSession = value; }
        }

        /// <summary>
        /// Loads the neural network of a model.
        /// </summary>
        /// <param name="package">The model with a network in the ONNX format.</param>
        /// <returns>The session that runs the network.</returns>
        /// <exception cref="System.ArgumentNullException">The model is <c>null</c>.</exception>
        /// <exception cref="System.ArgumentException">The model has no network.</exception>
        /// <exception cref="System.NotSupportedException">The network is not in the ONNX format.</exception>
        /// <exception cref="System.IO.FileNotFoundException">The file of the network is not found.</exception>
        /// <exception cref="System.IO.InvalidDataException">
        /// The file of the network is not valid, or the network differs from its description in the model.
        /// </exception>
        /// <exception cref="System.InvalidOperationException">
        /// The native library of ONNX Runtime is not found or does not support the device.
        /// </exception>
        public IModelSession Open(ModelPackage package)
        {
            if (package == null)
            {
                throw new ArgumentNullException(nameof(package));
            }

            ModelNetwork network = package.Network;
            if (network == null)
            {
                throw new ArgumentException(
                    "The model '" + package.Id + "' has no neural network to run.", nameof(package));
            }
            if (!string.Equals(network.Format, OnnxFormat, StringComparison.OrdinalIgnoreCase))
            {
                throw new NotSupportedException(
                    "The network of the model '" + package.Id + "' has the format '" + network.Format
                    + "', and the format 'onnx' is required.");
            }
            if (!File.Exists(network.FilePath))
            {
                throw new FileNotFoundException(
                    "The file of the network of the model '" + package.Id + "' is not found: '" + network.FilePath
                    + "'.",
                    network.FilePath);
            }

            SessionOptions options = null;
            InferenceSession session = null;
            try
            {
                options = CreateOptions();
                session = new InferenceSession(network.FilePath, options);
                int maxBatchTokenCount = batchTokenCount;
                if (maxBatchTokenCount == 0)
                {
                    // A processor gets every sequence alone and without the padding
                    maxBatchTokenCount = executionProvider == OnnxExecutionProvider.Cpu
                        ? 1
                        : DefaultDeviceBatchTokenCount;
                }

                OnnxModelSession result =
                    new OnnxModelSession(package.Id, network, session, options, maxBatchTokenCount);
                session = null;
                options = null;
                return result;
            }
            catch (OnnxRuntimeException exception)
            {
                throw new InvalidDataException(
                    "The network of the model '" + package.Id + "' is not loaded by ONNX Runtime: "
                    + exception.Message,
                    exception);
            }
            catch (DllNotFoundException exception)
            {
                throw CreateLibraryError(exception);
            }
            catch (EntryPointNotFoundException exception)
            {
                throw CreateProviderError(exception);
            }
            catch (TypeInitializationException exception)
            {
                throw CreateLibraryError(exception);
            }
            finally
            {
                if (session != null)
                {
                    session.Dispose();
                }
                if (options != null)
                {
                    options.Dispose();
                }
            }
        }

        private static InvalidOperationException CreateLibraryError(Exception exception)
        {
            return new InvalidOperationException(
                "The native library of ONNX Runtime is not loaded. The application gets it by a package of ONNX "
                + "Runtime: Microsoft.ML.OnnxRuntime for a processor, Microsoft.ML.OnnxRuntime.Gpu for CUDA or "
                + "Microsoft.ML.OnnxRuntime.DirectML for DirectML; check that the native assets of the package are "
                + "not excluded and that it has a library for the platform. The reason: " + exception.Message,
                exception);
        }

        private InvalidOperationException CreateProviderError(Exception exception)
        {
            return new InvalidOperationException(
                "The native library of ONNX Runtime of the application does not support the device "
                + executionProvider.ToString() + ". The package Microsoft.ML.OnnxRuntime.Gpu is required for CUDA, "
                + "and Microsoft.ML.OnnxRuntime.DirectML for DirectML; if another package brings the native library "
                + "of the processor, it is excluded by a reference to Microsoft.ML.OnnxRuntime with "
                + "ExcludeAssets=\"all\". The reason: " + exception.Message,
                exception);
        }

        private SessionOptions CreateOptions()
        {
            SessionOptions options = new SessionOptions();
            try
            {
                options.GraphOptimizationLevel = GraphOptimizationLevel.ORT_ENABLE_ALL;
                if (threadCount > 0)
                {
                    options.IntraOpNumThreads = threadCount;
                }

                try
                {
                    switch (executionProvider)
                    {
                        case OnnxExecutionProvider.Cuda:
                            options.AppendExecutionProvider_CUDA(deviceId);
                            break;
                        case OnnxExecutionProvider.DirectML:
                            // DirectML requires both settings
                            options.EnableMemoryPattern = false;
                            options.ExecutionMode = ExecutionMode.ORT_SEQUENTIAL;
                            options.AppendExecutionProvider_DML(deviceId);
                            break;
                    }
                }
                catch (OnnxRuntimeException exception)
                {
                    throw CreateProviderError(exception);
                }

                Action<SessionOptions> configure = configureSession;
                if (configure != null)
                {
                    configure.Invoke(options);
                }

                return options;
            }
            catch
            {
                options.Dispose();
                throw;
            }
        }
    }

    /// <summary>
    /// Runs a neural network of a model by a session of ONNX Runtime.
    /// </summary>
    /// <remarks>
    /// <para>
    /// The network is checked against its description when it is opened, so that a description that names an
    /// input or an output wrongly fails with a clear message instead of failing in the middle of a long operation.
    /// </para>
    /// <para>
    /// GroupDocs.Search gives a session one run of the network at a time: it divides the sequences into batches by
    /// <see cref="MaxBatchTokenCount"/>, completes the sequences of a batch to the longest of them and calls the
    /// session from one thread at a time. So a batch is passed to ONNX Runtime as it is. Several threads can call
    /// <see cref="Run"/> at the same time too; <see cref="Dispose"/> is called when no run is in progress.
    /// </para>
    /// </remarks>
    internal sealed class OnnxModelSession : IModelSession
    {
        private readonly string modelId;
        private readonly ModelNetwork network;
        private readonly SessionOptions options;
        private readonly InferenceSession session;
        private readonly string[] inputNames;
        private readonly bool[] inputIsInt32;
        private readonly string[] outputNames;
        private readonly int maxBatchTokenCount;
        private bool disposed;

        /// <summary>
        /// Initializes a new instance of the <see cref="OnnxModelSession"/> class.
        /// </summary>
        /// <param name="modelId">The identifier of the model for the messages.</param>
        /// <param name="network">The description of the network.</param>
        /// <param name="session">
        /// The session of ONNX Runtime with the network. It is disposed with the instance.
        /// </param>
        /// <param name="options">The options of the session. They are disposed with the instance.</param>
        /// <param name="maxBatchTokenCount">The greatest number of the tokens of a batch with the padding.</param>
        /// <exception cref="InvalidDataException">The network differs from its description.</exception>
        public OnnxModelSession(
            string modelId,
            ModelNetwork network,
            InferenceSession session,
            SessionOptions options,
            int maxBatchTokenCount)
        {
            this.modelId = modelId;
            this.network = network;
            this.session = session;
            this.options = options;
            this.maxBatchTokenCount = maxBatchTokenCount;

            List<string> names = new List<string>();
            names.Add(network.TokenInputName);
            names.Add(network.MaskInputName);
            if (network.SegmentInputName != null)
            {
                names.Add(network.SegmentInputName);
            }

            inputNames = names.ToArray();
            inputIsInt32 = new bool[inputNames.Length];
            for (int i = 0; i < inputNames.Length; i++)
            {
                inputIsInt32[i] = CheckInput(inputNames[i]);
            }

            foreach (string name in session.InputMetadata.Keys)
            {
                if (!names.Contains(name))
                {
                    throw new InvalidDataException(
                        "The network of the model '" + modelId + "' has the input '" + name
                        + "', which the description of the model does not name.");
                }
            }

            NodeMetadata output;
            if (!session.OutputMetadata.TryGetValue(network.OutputName, out output))
            {
                throw new InvalidDataException(
                    "The network of the model '" + modelId + "' has no output '" + network.OutputName
                    + "' that the description of the model names. The outputs of the network: "
                    + string.Join(", ", new List<string>(session.OutputMetadata.Keys).ToArray()) + ".");
            }
            if (!output.IsTensor || output.ElementDataType != TensorElementType.Float)
            {
                throw new InvalidDataException(
                    "The output '" + network.OutputName + "' of the network of the model '" + modelId
                    + "' is not a tensor of numbers of single precision.");
            }

            int[] dimensions = output.Dimensions;
            if (dimensions.Length != 2)
            {
                throw new InvalidDataException(
                    "The output '" + network.OutputName + "' of the network of the model '" + modelId + "' has "
                    + dimensions.Length.ToString(CultureInfo.InvariantCulture)
                    + " dimensions, and two are required: the sequences and the values of a sequence.");
            }

            // A dimension that is not fixed is not positive
            if (dimensions[1] > 0 && dimensions[1] != network.OutputSize)
            {
                throw new InvalidDataException(
                    "The network of the model '" + modelId + "' returns "
                    + dimensions[1].ToString(CultureInfo.InvariantCulture)
                    + " values for a sequence, and the description of the model declares "
                    + network.OutputSize.ToString(CultureInfo.InvariantCulture) + ".");
            }

            outputNames = new string[] { network.OutputName };
        }

        /// <summary>
        /// Gets the greatest number of the tokens, with the padding, of a batch that the session runs at once.
        /// </summary>
        public int MaxBatchTokenCount
        {
            get { return maxBatchTokenCount; }
        }

        /// <summary>
        /// Runs the network for a batch of sequences of tokens.
        /// </summary>
        /// <param name="batch">The batch: one run of the network.</param>
        /// <param name="output">The array that receives the values of every sequence.</param>
        public void Run(ModelBatch batch, float[] output)
        {
            if (batch == null)
            {
                throw new ArgumentNullException(nameof(batch));
            }
            if (output == null)
            {
                throw new ArgumentNullException(nameof(output));
            }
            if (disposed)
            {
                throw new ObjectDisposedException(GetType().Name);
            }

            int sequenceCount = batch.SequenceCount;
            long outputSize = (long)sequenceCount * network.OutputSize;
            if (output.Length < outputSize)
            {
                throw new ArgumentException(
                    "The array of the output has " + output.Length.ToString(CultureInfo.InvariantCulture)
                    + " elements, and the result has " + outputSize.ToString(CultureInfo.InvariantCulture) + ".",
                    nameof(output));
            }

            long[] shape = new long[] { sequenceCount, batch.SequenceLength };
            OrtValue[] inputs = new OrtValue[inputNames.Length];
            OrtValue[] outputs = new OrtValue[1];
            try
            {
                inputs[0] = CreateInput(batch.TokenIds, shape, inputIsInt32[0]);
                inputs[1] = CreateInput(batch.Mask, shape, inputIsInt32[1]);
                if (inputs.Length > 2)
                {
                    // A batch without segments has all its tokens in the first segment
                    int[] segmentIds = batch.SegmentIds;
                    inputs[2] = segmentIds != null
                        ? CreateInput(segmentIds, shape, inputIsInt32[2])
                        : CreateZeros(batch.TokenIds.Length, shape, inputIsInt32[2]);
                }

                // ONNX Runtime writes the result into the array of GroupDocs.Search
                outputs[0] = OrtValue.CreateTensorValueFromMemory(
                    OrtMemoryInfo.DefaultInstance,
                    new Memory<float>(output, 0, (int)outputSize),
                    new long[] { sequenceCount, network.OutputSize });
                using (RunOptions runOptions = new RunOptions())
                {
                    session.Run(runOptions, inputNames, inputs, outputNames, outputs);
                }
            }
            catch (OnnxRuntimeException exception)
            {
                throw new InvalidOperationException(
                    "The network of the model '" + modelId + "' is not run by ONNX Runtime: " + exception.Message,
                    exception);
            }
            finally
            {
                for (int i = 0; i < inputs.Length; i++)
                {
                    if (inputs[i] != null)
                    {
                        inputs[i].Dispose();
                    }
                }

                if (outputs[0] != null)
                {
                    outputs[0].Dispose();
                }
            }
        }

        /// <summary>
        /// Releases the session of ONNX Runtime.
        /// </summary>
        public void Dispose()
        {
            if (!disposed)
            {
                disposed = true;
                session.Dispose();
                options.Dispose();
            }
        }

        /// <summary>
        /// Creates an input of the network from the values of a batch.
        /// </summary>
        private static OrtValue CreateInput(int[] values, long[] shape, bool isInt32)
        {
            if (isInt32)
            {
                // The array of the batch is read by ONNX Runtime as it is
                return OrtValue.CreateTensorValueFromMemory(values, shape);
            }

            long[] wide = new long[values.Length];
            for (int i = 0; i < values.Length; i++)
            {
                wide[i] = values[i];
            }

            return OrtValue.CreateTensorValueFromMemory(wide, shape);
        }

        /// <summary>
        /// Creates an input of the network of zeros.
        /// </summary>
        private static OrtValue CreateZeros(int size, long[] shape, bool isInt32)
        {
            if (isInt32)
            {
                return OrtValue.CreateTensorValueFromMemory(new int[size], shape);
            }

            return OrtValue.CreateTensorValueFromMemory(new long[size], shape);
        }

        /// <summary>
        /// Checks an input of the network that the description of the model names.
        /// </summary>
        /// <returns><c>true</c> if the input takes 32-bit numbers, <c>false</c> if 64-bit ones.</returns>
        private bool CheckInput(string name)
        {
            NodeMetadata input;
            if (!session.InputMetadata.TryGetValue(name, out input))
            {
                throw new InvalidDataException(
                    "The network of the model '" + modelId + "' has no input '" + name
                    + "' that the description of the model names. The inputs of the network: "
                    + string.Join(", ", new List<string>(session.InputMetadata.Keys).ToArray()) + ".");
            }

            bool isInt32 = input.IsTensor && input.ElementDataType == TensorElementType.Int32;
            bool isInt64 = input.IsTensor && input.ElementDataType == TensorElementType.Int64;
            if (!isInt32 && !isInt64)
            {
                throw new InvalidDataException(
                    "The input '" + name + "' of the network of the model '" + modelId
                    + "' is not a tensor of 64-bit or 32-bit whole numbers.");
            }
            if (input.Dimensions.Length != 2)
            {
                throw new InvalidDataException(
                    "The input '" + name + "' of the network of the model '" + modelId + "' has "
                    + input.Dimensions.Length.ToString(CultureInfo.InvariantCulture)
                    + " dimensions, and two are required: the sequences and the tokens of a sequence.");
            }

            return isInt32;
        }
    }
}
