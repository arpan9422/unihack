'use client';

import { useEffect, useState } from 'react';
import { useParams } from 'next/navigation';
import Link from 'next/link';
import { api } from '@/lib/api';
import { SummaryCard } from "@/components/overview/SummaryCard";
import { ImageGallery } from "@/components/overview/ImageGallery";
import { KeyInfo } from "@/components/overview/KeyInfo";
import { FieldsTable } from "@/components/overview/FieldsTable";
import { ArrowLeft, Download, RefreshCw, PlayCircle } from 'lucide-react';
import { useAuth } from '@/lib/auth-context';

export default function OverviewPage() {
  const { id } = useParams();
  const { projectId } = useAuth();
  const [product, setProduct] = useState<any>(null);
  const [attributes, setAttributes] = useState<any[]>([]);
  const [sources, setSources] = useState<any[]>([]);
  const [conflicts, setConflicts] = useState<any[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [isStartingJob, setIsStartingJob] = useState(false);

  const fetchProductData = async () => {
    if (!id) return;
    setIsLoading(true);
    try {
      const productData = await api.getProduct(id as string);
      
      let attrs: any[] = [];
      let srcs: any[] = [];
      let confs: any[] = [];
      
      try { attrs = await api.getProductAttributes(id as string); } catch (e) {}
      try { srcs = await api.getProductSources(id as string); } catch (e) {}
      try { confs = await api.getProductConflicts(id as string); } catch (e) {}

      setAttributes(attrs);
      setSources(srcs);
      setConflicts(confs);

      const fields = attrs.map((attr: any) => ({
        id: attr.id,
        name: attr.attributeName,
        value: attr.valueText || String(attr.valueNumber || '-'),
        confidence: Math.round((attr.confidence || 0) * 100),
        source: srcs.length > 0 ? srcs[0]?.title || srcs[0]?.sourceUrl : 'AI Enrichment',
        status: attr.validationStatus === 'PASSED' ? 'Verified' :
                attr.validationStatus === 'FAILED' ? 'Needs Review' :
                attr.validationStatus === 'WARNING' ? 'Partially Verified' : 'Unverified',
        group: 'Specifications'
      }));

      setProduct({
        ...productData,
        title: productData.productName,
        id: productData.id,
        brand: productData.brand || '-',
        category: productData.category || '-',
        description: productData.description || 'No description available.',
        confidence: Math.round((productData.overallConfidence || 0) * 100),
        fields: fields.length > 0 ? fields : [],
        images: [],
        conflicts: confs.length,
        missingData: fields.filter((f: any) => f.confidence < 50).length,
      });
    } catch (err) {
      console.error(err);
    } finally {
      setIsLoading(false);
    }
  };

  const startJob = async () => {
    if (!id) return;
    setIsStartingJob(true);
    try {
      await api.createJob(id as string, { jobType: 'FULL_ENRICHMENT' });
      fetchProductData();
    } catch (err) {
      alert('Failed to start job.');
    } finally {
      setIsStartingJob(false);
    }
  };

  useEffect(() => {
    if (id) fetchProductData();
  }, [id]);

  if (isLoading || !product) {
    return (
      <div className="flex-1 flex items-center justify-center min-h-[500px]">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-indigo-600"></div>
      </div>
    );
  }

  return (
    <div className="space-y-6 max-w-[1400px] mx-auto">
      <div className="flex justify-between items-center">
        <div>
          <Link href="/catalog" className="inline-flex items-center gap-1.5 text-sm text-indigo-600 hover:text-indigo-700 font-medium mb-2">
            <ArrowLeft size={15} />
            Back to Catalog
          </Link>
          <h1 className="text-2xl font-bold text-gray-900">{product.productName}</h1>
          <p className="text-gray-500 mt-1">Product details and confidence analysis</p>
        </div>
        <div className="flex gap-3">
          <button
            onClick={startJob}
            disabled={isStartingJob}
            className="px-4 py-2.5 bg-indigo-600 text-white rounded-lg text-sm font-semibold hover:bg-indigo-700 transition-colors flex items-center gap-2 shadow-sm disabled:opacity-50"
          >
            {isStartingJob ? <RefreshCw size={16} className="animate-spin" /> : <PlayCircle size={16} />}
            {isStartingJob ? 'Starting...' : 'Run Enrichment'}
          </button>
          <button
            onClick={() => window.open(`${process.env.NEXT_PUBLIC_API_URL}/products/${id}/export/json`, '_blank')}
            className="px-4 py-2.5 border border-gray-300 bg-white rounded-lg text-sm font-medium text-gray-700 hover:bg-gray-50 transition-colors flex items-center gap-2"
          >
            <Download size={16} />
            Export JSON
          </button>
        </div>
      </div>

      <SummaryCard product={product} />

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-4">
          <div className="bg-white rounded-xl shadow-sm border border-gray-200 p-6 h-full">
            <ImageGallery images={product.images} />
          </div>
        </div>
        <div className="lg:col-span-8">
          <div className="bg-white rounded-xl shadow-sm border border-gray-200 p-6 h-full">
            <KeyInfo product={product} />
          </div>
        </div>
      </div>

      <div>
        <h3 className="text-lg font-bold text-gray-900 mb-4">Extracted Fields</h3>
        <FieldsTable fields={product.fields} />
      </div>

      {/* Stats Row */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        <div className="bg-white rounded-xl shadow-sm border border-gray-200 p-6">
          <div className="text-sm font-medium text-gray-500">Sources Found</div>
          <div className="text-3xl font-bold text-gray-900 mt-2">{sources.length}</div>
        </div>
        <div className="bg-white rounded-xl shadow-sm border border-gray-200 p-6">
          <div className="text-sm font-medium text-gray-500">Attributes Extracted</div>
          <div className="text-3xl font-bold text-gray-900 mt-2">{attributes.length}</div>
        </div>
        <div className="bg-white rounded-xl shadow-sm border border-gray-200 p-6">
          <div className="text-sm font-medium text-gray-500">Conflicts</div>
          <div className="text-3xl font-bold text-gray-900 mt-2">{conflicts.length}</div>
        </div>
      </div>
    </div>
  );
}
